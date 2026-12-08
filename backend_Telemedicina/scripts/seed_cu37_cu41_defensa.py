"""Carga aislada y repetible para la defensa ficticia CU37–CU41."""
from argparse import ArgumentParser
from datetime import date, datetime, time, timedelta, timezone
from hashlib import sha256
from io import BytesIO
from os import getenv
from pathlib import Path
from unittest.mock import patch
from uuid import UUID, uuid5

from botocore.exceptions import ClientError
from fastapi import HTTPException
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_password, verify_password
from app.modules.appointments.consultas import service as appointments
from app.modules.appointments.consultas.availability import turnos_agenda
from app.modules.appointments.consultas.schemas import CitaCreate
from app.modules.appointments.conversational_booking.availability import available_slots
from app.modules.appointments.conversational_booking.schemas import Preferences
from app.modules.appointments.lista_espera import service as waitlist
from app.modules.appointments.lista_espera.schemas import InscripcionEsperaCreate
from app.modules.appointments.models import Cita, Especialidad, HorarioMedico, ListaEspera, Medico, MedicoEspecialidad, ServicioMedico
from app.modules.appointments.availability import hora_local, se_solapan
from app.modules.auth.models import Clinica, Permiso, Rol, RolPermiso, Usuario
from app.modules.communications import teleconsulta_access as video
from app.modules.medical_records.laboratory_evolution import service as evolution
from app.modules.medical_records.laboratory_measurements import service as measurements
from app.modules.medical_records.laboratory_measurements.dependencies import reviewer
from app.modules.medical_records.laboratory_measurements.models import ExtractionJob
from app.modules.medical_records.laboratory_measurements.schemas import Confirm, Measurement
from app.modules.medical_records.laboratory_orders.models import ExamenLaboratorio
from app.modules.medical_records.laboratory_results import service as results
from app.modules.medical_records.laboratory_results.dependencies import Contexto
from app.modules.medical_records.laboratory_results.files import leer_y_validar
from app.modules.medical_records.laboratory_results.models import ResultadoLaboratorio
from app.modules.medical_records.models import Paciente
from app.modules.payments.models import Pago
from scripts.cu39_cu40_demo_reports import report_pdf

MARK = "Fixture CU37-CU41 defensa"
NAMESPACE = UUID("f0adae97-e73f-4a69-985d-43f71f4184fd")
SPECIALTY = "Medicina familiar ficticia CU41"
PATIENTS = ("Sarapaciente2", "Mateopaciente3", "Irenepaciente4", "Julianpaciente5", "Evapaciente6")
DOCTORS = ("Elenamedico4", "Gabrielmedico5")
ADMIN, RECEPTION, OUTSIDER = "Danieladmin4", "Inesrecepcion4", "Nadiapaciente7"
DOCUMENTS = {"documents:search", "documents:read:lab_results", "documents:download", "lab_results:read"}
WAIT = {"waitlist:read", "waitlist:write"}
PERMISSIONS = {
    "PACIENTE": WAIT | DOCUMENTS,
    "MEDICO": WAIT | DOCUMENTS | {"lab_results:create", "lab_results:review"},
    "ADMIN": WAIT | DOCUMENTS,
    "RECEPCION": WAIT | {"documents:search"},
}
HISTORY = ((date(2026, 11, 18), 85), (date(2026, 11, 25), 91), (date(2026, 12, 2), 88))
WINDOWS = ((0, 16), (1, 16), (0, 17), (1, 17), (0, 18))


def email(name):
    return f"{name.lower()}@telemedicina.com"


def ensure(condition, message):
    if not condition:
        raise ValueError(message)


def tagged_uuid(label):
    return uuid5(NAMESPACE, label)


def load_identity(conn, remote, fingerprint):
    if remote:
        database, tenant, timeline = conn.execute(text(
            "select current_database(),current_setting('neon.tenant_id',true),"
            "current_setting('neon.timeline_id',true)"
        )).one()
        digest = sha256(f"{database}:{tenant}:{timeline}".encode()).hexdigest()
        ensure(digest == fingerprint and database == "neondb" and tenant and timeline, "Identidad Neon inesperada.")
    revision = conn.execute(text("select version_num from alembic_version")).scalar_one()
    ensure(revision == "cu41_transcripcion_035", "El esquema necesita la revisión CU41.")
    ensure(conn.execute(text("select pg_try_advisory_lock(:key)"), {"key": 3741002}).scalar_one(),
           "Ya hay otra ejecución de población en este destino.")


def role_for(db, clinic, role):
    item = db.scalar(select(Rol).where(Rol.id_clinica == clinic, Rol.nombre == role))
    if item is not None:
        ensure(item.descripcion == MARK and item.estado == "ACTIVO", "El rol de la clínica no pertenece al fixture.")
        return item
    ids = dict(db.execute(select(Permiso.nombre, Permiso.id_permiso).where(
        Permiso.nombre.in_(PERMISSIONS[role]), Permiso.estado == "ACTIVO")).unique().all())
    ensure(PERMISSIONS[role] <= ids.keys(), "Faltan permisos activos en el catálogo instalado.")
    item = Rol(id_clinica=clinic, nombre=role, descripcion=MARK, estado="ACTIVO")
    db.add(item)
    db.flush()
    db.add_all(RolPermiso(id_rol=item.id_rol, id_permiso=key) for key in ids.values())
    return item


def identity_for(db, clinic, name, role):
    password = getenv(f"DEFENSA_PASSWORD_{role}")
    ensure(password, f"Falta la contraseña local del rol {role}.")
    item = role_for(db, clinic, role)
    existing = db.scalar(select(Usuario).where(Usuario.correo == email(name)))
    if existing is not None:
        ensure((existing.id_clinica, existing.id_rol, existing.nombres, existing.apellidos, existing.estado)
               == (clinic, item.id_rol, name, "Ficticio", "ACTIVO")
               and verify_password(password, existing.password_hash),
               f"Conflicto con la cuenta candidata {email(name)}. No se actualizará.")
        return existing
    user = Usuario(id_clinica=clinic, id_rol=item.id_rol, nombres=name, apellidos="Ficticio",
                   correo=email(name), password_hash=hash_password(password), estado="ACTIVO",
                   notificaciones_push=False, notificaciones_email=False, notificaciones_sms=False)
    db.add(user)
    db.flush()
    return user


def clinic_for(db, label):
    tenant = str(tagged_uuid(label))
    name = f"Clínica ficticia {label} CU41"
    clinic = db.scalar(select(Clinica).where(Clinica.tenant_id == tenant))
    if clinic is None:
        ensure(not db.scalar(select(Clinica.id_clinica).where(Clinica.nombre == name)), "Nombre de clínica ocupado.")
        clinic = Clinica(tenant_id=tenant, nombre=name, commercial_notes=MARK, estado="ACTIVO")
        db.add(clinic)
        db.flush()
    ensure(clinic.nombre == name and clinic.commercial_notes == MARK and clinic.estado == "ACTIVO",
           "La clínica no coincide con el fixture.")
    return clinic.id_clinica


def patient_for(db, user, index):
    ci = str(94041001 + index)
    row = db.scalar(select(Paciente).where(Paciente.id_usuario == user.id_usuario))
    if row is None:
        ensure(not db.scalar(select(Paciente.id_paciente).where(Paciente.ci == ci).limit(1)),
               "El identificador del perfil ficticio está ocupado.")
        row = Paciente(id_clinica=user.id_clinica, id_usuario=user.id_usuario, nombres=user.nombres,
                       apellidos=user.apellidos, ci=ci, genero=("F", "M")[index % 2],
                       fecha_nacimiento=date(1986 + index, 5, 10 + index), telefono="00000000",
                       estado="ACTIVO")
        db.add(row)
        db.flush()
    ensure(row.id_clinica == user.id_clinica and row.ci == ci and row.estado == "ACTIVO",
           "El perfil de paciente no coincide con el fixture.")
    return row


def doctor_for(db, user, index, specialty):
    license_number = f"FICT-CU41-{index + 1}"
    row = db.scalar(select(Medico).where(Medico.id_usuario == user.id_usuario))
    if row is None:
        ensure(not db.scalar(select(Medico.id_medico).where(Medico.matricula_profesional == license_number)),
               "Matrícula ficticia ocupada.")
        row = Medico(id_usuario=user.id_usuario, id_clinica=user.id_clinica, matricula_profesional=license_number)
        db.add(row)
        db.flush()
        db.add(MedicoEspecialidad(id_medico=row.id_medico, id_especialidad=specialty))
    ensure(row.id_clinica == user.id_clinica and row.matricula_profesional == license_number and row.estado.lower() == "activo",
           "El perfil médico no coincide con el fixture.")
    return row


def configure_services(db, doctor, index):
    services = {}
    for mode, start, end, minutes, price in (("PRESENCIAL", 8, 12, 30, 90), ("TELECONSULTA", 15, 20, 60, 110)):
        name = f"{MARK} {mode} {index + 1}"
        service = db.scalar(select(ServicioMedico).where(
            ServicioMedico.id_clinica == doctor.id_clinica, ServicioMedico.nombre == name))
        if service is None:
            service = ServicioMedico(id_clinica=doctor.id_clinica, nombre=name, modalidad=mode, hora_inicio=time(start),
                                     hora_fin=time(end), duracion_minutos=minutes, costo=price + 10 * index)
            db.add(service)
            db.flush()
            db.add_all(HorarioMedico(id_medico=doctor.id_medico, id_servicio=service.id_servicio, dia_semana=day)
                       for day in range(1, 8))
        ensure((service.hora_inicio, service.hora_fin, service.modalidad, service.duracion_minutos, service.costo)
               == (time(start), time(end), mode, minutes, price + 10 * index), "El servicio del fixture cambió.")
        services[mode] = service.id_servicio
    return services


def init_fixture(db):
    clinic = clinic_for(db, "Horizonte defensa")
    other = clinic_for(db, "Orilla aislamiento")
    users = [identity_for(db, clinic, name, "PACIENTE") for name in PATIENTS]
    patients = [patient_for(db, user, index) for index, user in enumerate(users)]
    outsider = identity_for(db, other, OUTSIDER, "PACIENTE")
    patient_for(db, outsider, len(PATIENTS))
    doctors = [identity_for(db, clinic, name, "MEDICO") for name in DOCTORS]
    identity_for(db, clinic, ADMIN, "ADMIN")
    receptionist = identity_for(db, clinic, RECEPTION, "RECEPCION")
    specialty = db.scalar(select(Especialidad).where(Especialidad.nombre == SPECIALTY))
    if specialty is None:
        specialty = Especialidad(nombre=SPECIALTY, descripcion=MARK, estado="activo")
        db.add(specialty)
        db.flush()
    ensure(specialty.descripcion == MARK, "Especialidad de demostración ya en uso.")
    profiles = [doctor_for(db, user, index, specialty.id_especialidad) for index, user in enumerate(doctors)]
    services = [configure_services(db, row, i) for i, row in enumerate(profiles)]
    if not db.scalar(select(ExamenLaboratorio.id_examen).where(
        ExamenLaboratorio.id_clinica == clinic, ExamenLaboratorio.codigo == "GLUCOSA")):
        db.add(ExamenLaboratorio(id_clinica=clinic, codigo="GLUCOSA", nombre="Glucosa", categoria="BIOQUIMICA", activo="SI"))
    db.commit()
    return clinic, users, patients, doctors, profiles, services, receptionist, outsider, specialty.id_especialidad


def seed_waitlist(db, clinic, user, patient, specialty, day, index):
    for retired in (True, False):
        marker = f"{MARK} espera {'retirada' if retired else 'activa'}"
        found = db.scalar(select(ListaEspera).where(
            ListaEspera.id_clinica == clinic, ListaEspera.id_paciente == patient.id_paciente, ListaEspera.motivo == marker))
        if found is not None:
            if retired and found.estado == "EN_ESPERA":
                waitlist.salir(db, found.id_lista_espera, user, clinic)
            continue
        # Retira la segunda solicitud antes de crear la activa, para respetar unicidad.
        row = waitlist.crear_inscripcion(db, InscripcionEsperaCreate(
            id_especialidad=specialty, fecha_deseada=day + timedelta(days=index + (4 if retired else 2)),
            motivo=marker), user, clinic)
        if retired:
            waitlist.salir(db, row.id_lista_espera, user, clinic)


def store_without_overwrite(key, content, mime):
    storage = results.storage
    if storage.backend == "local":
        path = storage.local_dir / key
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with path.open("xb") as stream:
                stream.write(content)
        except FileExistsError:
            ensure(path.read_bytes() == content, "El original local existente difiere.")
    else:
        try:
            storage._minio_client.put_object(
                Bucket=settings.MINIO_BUCKET, Key=key, Body=content, ContentType=mime, IfNoneMatch="*")
        except ClientError as error:
            if error.response["ResponseMetadata"]["HTTPStatusCode"] != 412 or storage.read(key) != content:
                raise


def seed_result(db, ctx, patient, day, value):
    slug = f"{patient.nombres.lower()}-{day.isoformat()}"
    identity = f"{patient.nombres} {patient.apellidos}"
    content = report_pdf(day, value, patient=identity, identity=patient.ci, expanded=False)
    file = leer_y_validar(BytesIO(content), f"fixture-cu41-{slug}.pdf", "application/pdf")
    marker = f"{MARK}. Medición precargada de material ficticio, sin extracción IA. {slug}"
    result = db.scalar(select(ResultadoLaboratorio).where(
        ResultadoLaboratorio.id_clinica == ctx.id_clinica, ResultadoLaboratorio.id_paciente == patient.id_paciente,
        ResultadoLaboratorio.observaciones == marker))
    if result is None:
        filename = f"resultado-lab-{ctx.id_clinica}-fixture-{tagged_uuid(slug).hex}.pdf"
        # Conserva el objeto determinista si hay un corte entre R2 y PostgreSQL. Un reintento lo verifica y reutiliza.
        with (patch.object(results.files, "nombre_para_almacenamiento", return_value=filename),
              patch.object(results.storage, "write", side_effect=store_without_overwrite),
              patch.object(results, "_borrar_archivo", return_value=None)):
            result = results.crear_manual(db, ctx, id_paciente=patient.id_paciente, codigo_examen="GLUCOSA",
                fecha_realizacion=day, laboratorio_origen="Laboratorio ficticio de defensa CU41", id_orden=None,
                observaciones=marker, archivo=file)
    ensure(result.hash_archivo == file.sha256 and results.storage.read(result.archivo_url) == content,
           f"Original inconsistente: {slug}.")
    job = db.get(ExtractionJob, result.id_resultado)
    operation = tagged_uuid("confirm:" + slug)
    if job is None:
        row = Measurement(id=tagged_uuid("row:" + slug), parametro="GLUCOSA", nombre_original="Glucosa",
                          tipo="NUMERICO", valor_original=str(value), valor_numerico=value,
                          unidad_original="mg/dL", unidad_normalizada="mg/dL",
                          fecha_examen=day, muestra="Suero", metodo="Enzimático", pagina=1, revisada=True)
        # El esquema requiere un trabajo padre y al menos un intento. La procedencia deja explícita la carga manual.
        job = ExtractionJob(id_resultado=result.id_resultado, id_clinica=ctx.id_clinica,
            estado="BORRADOR", revision=0, intentos=1, plazo=datetime.now(timezone.utc),
            identidad="VERIFICADA", verificacion={"fuente":"FIXTURE_MANUAL_CU41", "motivo":marker},
            filas=[row.model_dump(mode="json")])
        db.add(job)
        db.commit()
    ensure(job.verificacion and job.verificacion.get("fuente") == "FIXTURE_MANUAL_CU41",
           "El trabajo existente no pertenece a esta precarga.")
    measurements.confirm(db, ctx, result.id_resultado, Confirm(revision=job.revision, operacion=operation))
    return result.id_resultado


def seed_virtual(db, clinic, actor, patient, doctor, specialty, service, day, hour):
    marker = f"{MARK} videollamada {day.isoformat()}"
    previous = db.scalar(select(Cita).where(
        Cita.id_clinica == clinic, Cita.id_paciente == patient.id_paciente, Cita.motivo == marker))
    if previous is not None:
        return previous
    now = video.ahora_local()
    available = turnos_agenda(db, tenant_id=clinic, id_medico=doctor.id_medico, fecha=day, id_servicio=service)
    own = db.execute(select(Cita.hora_inicio, Cita.hora_fin).where(
        Cita.id_clinica == clinic, Cita.id_paciente == patient.id_paciente, Cita.fecha_cita == day,
        Cita.estado.not_in(("CANCELADA", "ELIMINADA")))).all()
    slot = next((s for s in available if s.disponible and s.inicio >= time(hour)
                 and datetime.combine(day, s.inicio, tzinfo=now.tzinfo) > now
                 and not any(se_solapan(s.inicio, s.fin, hora_local(a), hora_local(b)) for a, b in own)), None)
    ensure(slot is not None, "La agenda no tiene otra ventana ficticia disponible.")
    # Reutiliza la validación y el bloqueo de agenda. La precarga no produce ningún evento de notificación.
    with patch("app.modules.communications.notificaciones.hooks.notificar_cita_creada", return_value=None):
        response = appointments.crear_cita(db, CitaCreate(id_paciente=patient.id_paciente,
            id_medico=doctor.id_medico, id_especialidad=specialty, id_servicio=service, fecha_cita=day,
            hora_inicio=slot.inicio.isoformat(), hora_fin=slot.fin.isoformat(), tipo_consulta="TELECONSULTA",
            estado="CONFIRMADA", motivo=marker), tenant_id=clinic, current_user=actor)
    return db.get(Cita, response.id_cita)


def assert_forbidden(check):
    try:
        check()
    except HTTPException as error:
        if error.status_code in (403, 404):
            return
        raise
    except results.ResultadoError as error:
        if error.status_code in (403, 404):
            return
        raise
    raise ValueError("El aislamiento de este recurso no se comprobó.")


def verify(db, clinic, users, patients, doctors, outsider, appointment_rows, reports, day, specialty):
    catalog = {SPECIALTY: specialty}
    prefs = Preferences(especialidad=SPECIALTY, fecha=day, franja="MANANA", modalidad="PRESENCIAL")
    booking = available_slots(db, clinic, prefs, catalog, video.ahora_local())
    ensure(len(booking) >= 2, "No quedan dos turnos libres en la búsqueda conversacional.")
    print("CU38 presencial", day, len(booking), "opciones;", [(s["hora_inicio"], s["id_medico"]) for s in booking])
    for i, (user, patient, appointment) in enumerate(zip(users, patients, appointment_rows, strict=True)):
        medico, _ = WINDOWS[i]
        actor = doctors[medico]
        start = datetime.combine(day, hora_local(appointment.hora_inicio), tzinfo=video.ahora_local().tzinfo)
        ensure(video.estado_acceso(db, appointment, start) in {"DISPONIBLE", "FINALIZADA"}, "Cita sin acceso previsto.")
        for caller in (actor, user):
            ensure(video.acceso_por_cita(db, caller, clinic, appointment.id_cita).id_cita == appointment.id_cita,
                   "No se recuperó la cita exacta.")
        assert_forbidden(lambda: video.acceso_por_cita(db, users[(i + 1) % len(users)], clinic, appointment.id_cita))
        assert_forbidden(lambda: video.acceso_por_cita(db, outsider, outsider.id_clinica, appointment.id_cita))
        own = waitlist.mis_inscripciones(db, user, clinic)
        ensure(own and all(row.id_paciente == patient.id_paciente for row in own), "Lista de espera fuera de titularidad.")
        if reports:
            report_ids = reports[i]
            series = evolution.read(db, clinic, patient.id_paciente, "GLUCOSA", None, None)
            ctx = Contexto(user.id_usuario, clinic, user.id_rol, "PACIENTE")
            assert_forbidden(lambda: evolution.read(db, outsider.id_clinica, patient.id_paciente, "GLUCOSA", None, None))
            assert_forbidden(lambda: results.obtener_visible(db, ctx, results.permisos_efectivos(db, ctx), reports[(i+1) % len(users)][0]))
            ensure(any(group.comparable and len(group.puntos) >= 3 for group in series.series), "Faltan puntos comparables.")
            ensure(set(report_ids) <= {entry.id_resultado for entry in series.mediciones}, "Faltan resultados en evolución.")
        else:
            report_ids = []
        payments = db.scalars(select(Pago).where(Pago.id_cita == appointment.id_cita)).all()
        print("PACIENTE", user.correo, patient.id_paciente,
              "ESPERA", [(entry.id_lista_espera, entry.estado) for entry in own], "LAB", report_ids,
              "VIDEO", appointment.id_cita, actor.correo, day.isoformat(), appointment.hora_inicio, appointment.hora_fin,
              "PAGOS", len(payments), "SALA", video.sesion_de_cita(db, appointment) is not None)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--fecha", type=date.fromisoformat, required=True, help="Fecha de las cinco citas en America/La_Paz")
    parser.add_argument("--muestras", type=Path, help="Carpeta local para informes nuevos pendientes de cargar")
    parser.add_argument("--solo-citas", action="store_true", help="Prepara las ventanas de otra fecha")
    parser.add_argument("--huella-neon", help="SHA-256 de base:tenant:timeline previamente verificados y respaldados")
    args = parser.parse_args()
    now = video.ahora_local()
    ensure(now.date() <= args.fecha <= now.date() + timedelta(days=90)
           and (args.fecha > now.date() or now.time() < time(16)), "Selecciona una fecha útil, antes del primer turno.")
    ensure(not any((settings.OUTBOX_ENTREGA_ACTIVA, settings.OUTBOX_WORKER_ACTIVO, settings.EMAIL_ENABLED,
        settings.SUBSCRIPTION_CYCLE_WORKER_ENABLED))
        and getenv("BILLING_CU36_WORKER_ENABLED", "").lower() in {"0", "false", "off", "no"}
        and settings.SMS_PROVIDER == "console", "Desactiva trabajadores y entregas primero.")
    url = make_url(settings.DATABASE_URL)
    remote = args.huella_neon is not None
    ensure(url.get_backend_name() == "postgresql", "Este fixture necesita PostgreSQL.")
    if remote:
        ensure(url.host.endswith(".neon.tech") and "-pooler." not in url.host and url.query.get("sslmode") == "verify-full"
               and settings.STORAGE_BACKEND == "r2" and settings.MINIO_SECURE,
               "Neon exige conexión directa con TLS verificado y R2 configurado.")
    else:
        ensure(url.host in {"localhost", "127.0.0.1", "::1"} and url.database.startswith("cu41_defensa_")
               and settings.STORAGE_BACKEND == "local", "Se esperaba PostgreSQL y almacenamiento aislados.")
    engine = create_engine(url, hide_parameters=True, connect_args={"connect_timeout":10})
    with engine.connect() as lock, Session(engine) as db:
        load_identity(lock, remote, args.huella_neon)
        if args.solo_citas:
            db.execute(text("SET TRANSACTION READ ONLY"))
            ensure(db.scalar(select(Clinica.id_clinica).where(Clinica.tenant_id == str(tagged_uuid("Horizonte defensa")))),
                   "Completa la población inicial antes de renovar las ventanas.")
        clinic, users, patients, doctors, profiles, services, reception, outsider, specialty = init_fixture(db)
        print(f"CLINICA {clinic} OTRA {outsider.id_clinica}", flush=True)
        reports = []
        if not args.solo_citas:
            for i, (user, patient) in enumerate(zip(users, patients, strict=True)):
                seed_waitlist(db, clinic, user, patient, specialty, args.fecha, i)
                actor = doctors[WINDOWS[i][0]]
                ctx = reviewer(Contexto(actor.id_usuario, clinic, actor.id_rol, "MEDICO"), db)
                reports.append([seed_result(db, ctx, patient, day, base + i * 3) for day, base in HISTORY])
                if args.muestras:
                    args.muestras.mkdir(parents=True, exist_ok=True)
                    content = report_pdf(date(2026, 12, 7), 93 + i * 3, patient=f"{patient.nombres} {patient.apellidos}",
                                         identity=patient.ci)
                    destination = args.muestras / f"cu39-nuevo-{user.nombres.lower()}.pdf"
                    try:
                        with destination.open("xb") as sample:
                            sample.write(content)
                    except FileExistsError:
                        ensure(destination.read_bytes() == content, "La ruta de muestra ya contiene otro archivo.")
        appointment_rows = [
            seed_virtual(db, clinic, reception, patient, profiles[m], specialty, services[m]["TELECONSULTA"], args.fecha, h)
            for patient, (m, h) in zip(patients, WINDOWS, strict=True)]
        verify(db, clinic, users, patients, doctors, outsider, appointment_rows, reports, args.fecha, specialty)


if __name__ == "__main__":
    main()
