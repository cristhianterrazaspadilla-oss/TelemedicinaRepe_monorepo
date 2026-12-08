"""Reserve a fictional, conflict-free room window in the isolated CU37 fixture."""
from argparse import ArgumentParser
from datetime import date, datetime, timedelta, time

from sqlalchemy import create_engine, or_, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import settings
from app.modules.appointments.availability import hora_local
from app.modules.appointments.models import Cita, Especialidad, Medico
from app.modules.auth.models import Permiso, Rol, RolPermiso, Usuario
from app.modules.communications.teleconsulta_access import ahora_local, sesion_de_cita
from app.modules.medical_records.laboratory_orders.models import ExamenLaboratorio
from app.modules.medical_records.models import Paciente
from scripts.seed_cu37_local import seed

MARKER = "Demostración ficticia local CU15–CU37"


def prepare(db, requested=None, duration_minutes=90):
    seed(db)
    patient = db.scalar(select(Paciente).join(Usuario, Paciente.id_usuario == Usuario.id_usuario)
                        .where(Usuario.correo == "anapaciente1@telemedicina.com"))
    doctor = db.scalar(select(Medico).join(Usuario, Medico.id_usuario == Usuario.id_usuario)
                       .where(Usuario.correo == "elisamedico1@telemedicina.com", Medico.id_clinica == patient.id_clinica))
    specialty = db.scalar(select(Especialidad).where(Especialidad.nombre == "Medicina familiar ficticia CU37"))
    now = ahora_local().replace(second=0, microsecond=0)
    preferred = requested or now - timedelta(minutes=now.minute % 5)
    appointments = db.scalars(select(Cita).where(
        Cita.id_clinica == patient.id_clinica, Cita.fecha_cita >= now.date(),
        Cita.estado.in_(("PENDIENTE", "CONFIRMADA", "COMPLETADA")),
        or_(Cita.id_medico == doctor.id_medico, Cita.id_paciente == patient.id_paciente),
    )).all()
    for row in appointments:
        if (row.motivo == MARKER and row.estado == "CONFIRMADA" and row.fecha_cita == preferred.date()
                and hora_local(row.hora_inicio) <= preferred.time() < hora_local(row.hora_fin)):
            room = sesion_de_cita(db, row)
            if not room or not room.fecha_fin:
                return row

    # Prefer immediate availability for the manual rehearsal. Keep each window on one calendar day.
    start = preferred
    for _ in range(7 * 24 * 12):
        end = start + timedelta(minutes=duration_minutes)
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


def enable_demo_laboratory(db, clinic_id):
    role = db.scalar(select(Rol).join(Usuario, Usuario.id_rol == Rol.id_rol).where(
        Usuario.correo == "elisamedico1@telemedicina.com",
        Rol.id_clinica == clinic_id, Rol.descripcion == "Fixture CU37",
    ))
    if role is None:
        raise SystemExit("No se encontró el rol ficticio de la médica.")
    read_catalog = db.scalar(select(Permiso).where(Permiso.nombre == "lab_orders:read"))
    if read_catalog is None:
        read_catalog = Permiso(nombre="lab_orders:read", modulo="lab_orders", accion="read", estado="ACTIVO")
        db.add(read_catalog)
        db.flush()
    ids = db.scalars(select(Permiso.id_permiso).where(
        Permiso.nombre.in_({"lab_results:create", "lab_results:review", "lab_orders:read"}),
        Permiso.estado == "ACTIVO",
    )).all()
    if len(ids) != 3:
        raise SystemExit("Faltan los permisos activos de laboratorio del esquema local.")
    current = set(db.scalars(select(RolPermiso.id_permiso).where(RolPermiso.id_rol == role.id_rol)))
    db.add_all(RolPermiso(id_rol=role.id_rol, id_permiso=permission) for permission in set(ids) - current)
    if db.scalar(select(ExamenLaboratorio.id_examen).where(
        ExamenLaboratorio.id_clinica == clinic_id, ExamenLaboratorio.codigo == "GLUCOSA",
    )) is None:
        db.add(ExamenLaboratorio(id_clinica=clinic_id, codigo="GLUCOSA", nombre="Glucosa",
                                 categoria="BIOQUIMICA", activo="SI"))



if __name__ == "__main__":
    url = make_url(settings.DATABASE_URL)
    if url.get_backend_name() != "postgresql" or url.host not in {"127.0.0.1", "localhost", "::1"} or url.database != "cu37_consultas":
        raise SystemExit("El fixture requiere PostgreSQL local y la base cu37_consultas.")
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--fecha", type=date.fromisoformat)
    parser.add_argument("--hora", type=time.fromisoformat, default=time(9))
    parser.add_argument("--laboratorio", action="store_true", help="Habilitar carga y revisión al rol médico del fixture")
    parser.add_argument("--duracion", type=int, default=90, help="Minutos de la ventana ficticia nueva")
    args = parser.parse_args()
    if not 15 <= args.duracion <= 180:
        parser.error("La duración debe estar entre 15 y 180 minutos.")
    now = ahora_local()
    requested = datetime.combine(args.fecha, args.hora, now.tzinfo) if args.fecha else None
    if requested and requested < now:
        parser.error("La fecha y hora indicadas deben estar en el futuro.")
    with Session(create_engine(url)) as db, db.begin():
        row = prepare(db, requested=requested, duration_minutes=args.duracion)
        if args.laboratorio:
            enable_demo_laboratory(db, row.id_clinica)
        print(f"Cita {row.id_cita} · Clínica {row.id_clinica} · Paciente {row.id_paciente} · Médico {row.id_medico} · "
              f"{row.fecha_cita:%d/%m/%Y} {row.hora_inicio}–{row.hora_fin} · America/La_Paz")
