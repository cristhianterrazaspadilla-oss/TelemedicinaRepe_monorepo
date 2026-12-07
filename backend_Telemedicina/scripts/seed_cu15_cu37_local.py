"""Reserve a fictional, conflict-free room window in the isolated CU37 fixture."""
from datetime import timedelta, time

from sqlalchemy import create_engine, or_, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import settings
from app.modules.appointments.availability import hora_local
from app.modules.appointments.models import Cita, Especialidad, Medico
from app.modules.auth.models import Usuario
from app.modules.communications.teleconsulta_access import ahora_local, sesion_de_cita
from app.modules.medical_records.models import Paciente
from scripts.seed_cu37_local import seed

MARKER = "Demostración ficticia local CU15–CU37"


def prepare(db):
    seed(db)
    patient = db.scalar(select(Paciente).join(Usuario, Paciente.id_usuario == Usuario.id_usuario)
                        .where(Usuario.correo == "anapaciente1@telemedicina.com"))
    doctor = db.scalar(select(Medico).join(Usuario, Medico.id_usuario == Usuario.id_usuario)
                       .where(Usuario.correo == "elisamedico1@telemedicina.com", Medico.id_clinica == patient.id_clinica))
    specialty = db.scalar(select(Especialidad).where(Especialidad.nombre == "Medicina familiar ficticia CU37"))
    now = ahora_local().replace(second=0, microsecond=0)
    appointments = db.scalars(select(Cita).where(
        Cita.id_clinica == patient.id_clinica, Cita.fecha_cita >= now.date(),
        Cita.estado.in_(("PENDIENTE", "CONFIRMADA", "COMPLETADA")),
        or_(Cita.id_medico == doctor.id_medico, Cita.id_paciente == patient.id_paciente),
    )).all()
    for row in appointments:
        if (row.motivo == MARKER and row.estado == "CONFIRMADA" and row.fecha_cita == now.date()
                and hora_local(row.hora_inicio) <= now.time() < hora_local(row.hora_fin)):
            room = sesion_de_cita(db, row)
            if not room or not room.fecha_fin:
                return row

    # Prefer immediate availability for the manual rehearsal. Keep each window on one calendar day.
    start = now - timedelta(minutes=now.minute % 5)
    for _ in range(7 * 24 * 12):
        end = start + timedelta(minutes=90)
        if end.date() == start.date() and not any(
            row.fecha_cita == start.date()
            and (hora_local(row.hora_inicio) or time.min) < end.time()
            and start.time() < (hora_local(row.hora_fin) or time.max)
            for row in appointments
        ):
            break
        start += timedelta(minutes=5)
    else:
        raise SystemExit("No se encontró una franja libre para el fixture.")

    row = Cita(id_clinica=patient.id_clinica, id_paciente=patient.id_paciente, id_medico=doctor.id_medico,
               id_especialidad=specialty.id_especialidad, fecha_cita=start.date(),
               hora_inicio=start.strftime("%H:%M"), hora_fin=end.strftime("%H:%M"),
               fecha_hora_inicio=start.replace(tzinfo=None), fecha_hora_fin=end.replace(tzinfo=None),
               estado="CONFIRMADA", modalidad="TELEMEDICINA", tipo_consulta="TELEMEDICINA", motivo=MARKER)
    db.add(row)
    db.flush()
    return row


if __name__ == "__main__":
    url = make_url(settings.DATABASE_URL)
    if url.get_backend_name() != "postgresql" or url.host not in {"127.0.0.1", "localhost", "::1"} or url.database != "cu37_consultas":
        raise SystemExit("El fixture requiere PostgreSQL local y la base cu37_consultas.")
    with Session(create_engine(url)) as db, db.begin():
        row = prepare(db)
        print(f"Cita {row.id_cita} · Clínica {row.id_clinica} · Paciente {row.id_paciente} · Médico {row.id_medico} · "
              f"{row.fecha_cita:%d/%m/%Y} {row.hora_inicio}–{row.hora_fin} · America/La_Paz")
