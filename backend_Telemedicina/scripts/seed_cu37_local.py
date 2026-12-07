"""Populate the isolated PostgreSQL database cu37_consultas with fictional records."""
from datetime import date, time, timedelta

from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_password
from app.modules.appointments.agenda.service import hoy_agenda
from app.modules.appointments.models import (
    Cita, Especialidad, HorarioMedico, ListaEspera, Medico, MedicoEspecialidad, ServicioMedico,
)
from app.modules.auth.models import Clinica, Permiso, Rol, RolPermiso, Usuario
from app.modules.medical_records.clinical_documents.models import DocumentoClinico
from app.modules.medical_records.models import Paciente


def seed(db: Session):
    name = "Clínica ficticia Aurora CU37"
    if db.scalar(select(Clinica.id_clinica).where(Clinica.nombre == name)):
        return
    clinic = Clinica(nombre=name)
    other_clinic = Clinica(nombre="Clínica ficticia Brisa CU37")
    db.add_all([clinic, other_clinic])
    db.flush()
    entries = (
        ("Anapaciente1", "PACIENTE", "paciente123", clinic),
        ("Mariopaciente2", "PACIENTE", "paciente123", clinic),
        ("Elenapaciente3", "PACIENTE", "paciente123", other_clinic),
        ("Elisamedico1", "MEDICO", "medico123", clinic),
        ("Diegomedico2", "MEDICO", "medico123", clinic),
        ("Tomasmedico3", "MEDICO", "medico123", other_clinic),
        ("Pedroadmin1", "ADMIN", "admin123", clinic),
        ("Luciarecepcion1", "RECEPCION", "recepcion123", clinic),
        ("Rosaadmin1", "Super Administrador", "admin123", None),
    )
    users = []
    roles = {}
    for name, role, password, tenant in entries:
        tenant_id = tenant.id_clinica if tenant else None
        if (tenant_id, role) not in roles:
            item = Rol(id_clinica=tenant_id, nombre=role, descripcion="Fixture CU37")
            db.add(item)
            db.flush()
            roles[(tenant_id, role)] = item
            if tenant_id:
                codes = {"waitlist:read", "documents:search", "documents:read:certificates",
                         "documents:read:prescriptions", "documents:read:lab_orders", "lab_orders:read"}
                if role != "RECEPCION":
                    codes |= {"documents:read:lab_results", "lab_results:read", "prescriptions:read"}
                ids = db.scalars(select(Permiso.id_permiso).where(Permiso.nombre.in_(codes))).all()
                db.add_all(RolPermiso(id_rol=item.id_rol, id_permiso=key) for key in ids)
        user = Usuario(id_clinica=tenant_id, id_rol=roles[(tenant_id, role)].id_rol, nombres=name,
                       apellidos="Ficticio", correo=f"{name.lower()}@telemedicina.com",
                       estado="ACTIVO", password_hash=hash_password(password))
        db.add(user)
        users.append(user)
    db.flush()

    patients = [
        Paciente(id_clinica=u.id_clinica, id_usuario=u.id_usuario, nombres=u.nombres, apellidos=u.apellidos,
                 ci=f"3700{i}", fecha_nacimiento=date(1988, 2, 12), genero="F", telefono="70000037")
        for i, u in enumerate(users[:3])
    ]
    doctors = [
        Medico(id_clinica=u.id_clinica, id_usuario=u.id_usuario, matricula_profesional=f"CU37-{i}")
        for i, u in enumerate(users[3:6])
    ]
    specialty = Especialidad(nombre="Medicina familiar ficticia CU37")
    db.add_all([*patients, *doctors, specialty])
    db.flush()
    today = hoy_agenda()
    for doctor in doctors:
        fee = ServicioMedico(id_clinica=doctor.id_clinica, nombre="Consulta CU37", modalidad="PRESENCIAL",
                             hora_inicio=time(14), hora_fin=time(16), duracion_minutos=30, costo=100)
        db.add(fee)
        db.flush()
        db.add(MedicoEspecialidad(id_medico=doctor.id_medico, id_especialidad=specialty.id_especialidad))
        db.add(HorarioMedico(id_medico=doctor.id_medico, id_servicio=fee.id_servicio,
                             dia_semana=(today + timedelta(days=2)).isoweekday()))
    appointment_rows = (
        (0, 0, -3, "09:00", "COMPLETADA"), (0, 0, -2, "09:00", "PENDIENTE"),
        (0, 0, 1, "09:00", "PENDIENTE"), (0, 0, 1, "10:00", "CONFIRMADA"),
        (0, 0, 2, "09:00", "PENDIENTE"), (0, 1, 2, "11:00", "PENDIENTE"),
        (0, 0, 3, "11:30", "CANCELADA"), (1, 0, 1, "12:00", "PENDIENTE"),
        (2, 2, 1, "08:00", "PENDIENTE"),
    )
    for pi, di, days, hour, state in appointment_rows:
        patient, doctor = patients[pi], doctors[di]
        start = time.fromisoformat(hour)
        end = time(start.hour, 30) if start.minute == 0 else time(start.hour + 1)
        db.add(Cita(id_clinica=patient.id_clinica, id_paciente=patient.id_paciente, id_medico=doctor.id_medico,
                    id_especialidad=specialty.id_especialidad, fecha_cita=today + timedelta(days=days),
                    hora_inicio=hour, hora_fin=end.strftime("%H:%M"), estado=state,
                    modalidad="PRESENCIAL", tipo_consulta="PRESENCIAL"))
    for i, (pi, kind) in enumerate(((0, "CERTIFICADO"), (0, "RECETA"), (0, "RESULTADO_LAB"),
                                     (1, "ORDEN_LAB"), (2, "CERTIFICADO"))):
        patient = patients[pi]
        db.add(DocumentoClinico(id_clinica=patient.id_clinica, id_paciente=patient.id_paciente,
                                tipo_documento=kind, titulo=f"Documento ficticio {i}", archivo_url=f"fixture/cu37/{i}.pdf",
                                hash_archivo=f"{i:064x}", fecha_documento=today - timedelta(days=i)))
    for i, patient in enumerate(patients):
        db.add(ListaEspera(id_clinica=patient.id_clinica, id_paciente=patient.id_paciente,
                           id_especialidad=specialty.id_especialidad, fecha_deseada=today + timedelta(days=i + 3)))


if __name__ == "__main__":
    url = make_url(settings.DATABASE_URL)
    if url.get_backend_name() != "postgresql" or url.host not in {"127.0.0.1", "localhost", "::1"} or url.database != "cu37_consultas":
        raise SystemExit("El fixture requiere PostgreSQL local y la base cu37_consultas.")
    with Session(create_engine(url)) as db, db.begin():
        seed(db)
    print("Fixture CU37 disponible en cu37_consultas.")
