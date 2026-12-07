"""Access to the existing virtual room, with no side effects on inspection."""
from datetime import date, datetime

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.modules.appointments.agenda.service import ZONA_AGENDA
from app.modules.appointments.availability import hora_local
from app.modules.appointments.consultas.availability import modalidad
from app.modules.appointments.consultas.service import alcance_listado_citas, verificar_rol_citas
from app.modules.appointments.models import Cita, Medico
from app.modules.auth.models import Clinica, Usuario

from .models import SesionTeleconsulta
from .schemas import AccesoTeleconsultaDTO


def ahora_local() -> datetime:
    return datetime.now(ZONA_AGENDA)


def es_virtual(cita: Cita) -> bool:
    return modalidad((cita.modalidad or "").strip() or cita.tipo_consulta or "") == "TELECONSULTA"


def buscar_participante(db: Session, user: Usuario, clinic: int, id_cita: int) -> tuple[Cita, str]:
    role = verificar_rol_citas(db, user, clinic)
    if role not in {"PACIENTE", "MEDICO"}:
        raise HTTPException(404, "Cita no encontrada")
    stmt = alcance_listado_citas(db, select(Cita).join(Cita.paciente), clinic, user)
    row = db.scalar(stmt.where(Cita.id_cita == id_cita).options(
        joinedload(Cita.paciente), joinedload(Cita.medico).joinedload(Medico.usuario), joinedload(Cita.especialidad),
    ))
    if row is None:
        raise HTTPException(404, "Cita no encontrada")
    return row, role


def _sesiones(cita: Cita | type[Cita]):
    return select(SesionTeleconsulta).where(
        SesionTeleconsulta.id_clinica == cita.id_clinica,
        SesionTeleconsulta.id_cita == cita.id_cita,
        SesionTeleconsulta.id_medico == cita.id_medico,
        SesionTeleconsulta.id_paciente == cita.id_paciente,
    ).order_by(SesionTeleconsulta.id_teleconsulta.desc()).limit(1)


def sesion_de_cita(db: Session, cita: Cita) -> SesionTeleconsulta | None:
    return db.scalar(_sesiones(cita))


def _limites(cita: Cita, now: datetime):
    start = hora_local(cita.hora_inicio)
    end = hora_local(cita.hora_fin)
    if not (cita.fecha_cita and start and end and start < end):
        return None, None
    return (
        datetime.combine(cita.fecha_cita, start, tzinfo=now.tzinfo),
        datetime.combine(cita.fecha_cita, end, tzinfo=now.tzinfo),
    )


def estado_acceso(db: Session, cita: Cita, now: datetime) -> str:
    if not es_virtual(cita) or not cita.id_medico:
        return "NO_DISPONIBLE"
    state = (cita.estado or "").upper()
    if state == "PENDIENTE":
        return "PENDIENTE"
    if state == "COMPLETADA":
        return "FINALIZADA"
    if state != "CONFIRMADA":
        return "NO_DISPONIBLE"
    session = sesion_de_cita(db, cita)
    if session and (session.estado == "FINALIZADA" or session.fecha_fin):
        return "FINALIZADA"
    start, end = _limites(cita, now)
    if start is None or end is None:
        return "NO_DISPONIBLE"
    if now < start:
        return "ANTES_DEL_HORARIO"
    return "DISPONIBLE" if now < end else "FUERA_DE_HORARIO"


def describir(db: Session, cita: Cita, role: str, now: datetime) -> AccesoTeleconsultaDTO:
    doctor = cita.medico.usuario
    patient = cita.paciente
    clinic = db.get(Clinica, cita.id_clinica)
    return AccesoTeleconsultaDTO(
        id_cita=cita.id_cita, rol=role, fecha=cita.fecha_cita, hora_inicio=cita.hora_inicio,
        hora_fin=cita.hora_fin, estado=cita.estado, acceso=estado_acceso(db, cita, now),
        medico=f"{doctor.nombres or ''} {doctor.apellidos or ''}".strip() if doctor else "Médico asignado",
        paciente=f"{patient.nombres or ''} {patient.apellidos or ''}".strip(),
        especialidad=cita.especialidad.nombre if cita.especialidad else None,
        clinica=clinic.nombre if clinic else "", id_paciente=patient.id_paciente,
    )


def acceso_por_cita(db: Session, user: Usuario, clinic: int, id_cita: int) -> AccesoTeleconsultaDTO:
    row, role = buscar_participante(db, user, clinic, id_cita)
    if not es_virtual(row) or row.medico is None or row.medico.id_clinica != clinic:
        raise HTTPException(404, "Videoconsulta no encontrada")
    return describir(db, row, role, ahora_local())


def listar_virtuales(
    db: Session, user: Usuario, clinic: int, *, fecha: date | None = None,
    solo_actual: bool = False, limit: int = 2,
) -> list[AccesoTeleconsultaDTO]:
    role = verificar_rol_citas(db, user, clinic)
    if role not in {"PACIENTE", "MEDICO"}:
        raise HTTPException(403, "Disponible para participantes de la videoconsulta")
    now = ahora_local()
    raw_mode = func.coalesce(func.nullif(func.trim(Cita.modalidad), ""), Cita.tipo_consulta)
    stmt = alcance_listado_citas(db, select(Cita).join(Cita.paciente).join(Cita.medico), clinic, user)
    stmt = stmt.where(
        func.upper(func.trim(raw_mode)).in_(("TELEMEDICINA", "TELECONSULTA", "VIRTUAL")),
        Cita.estado.in_(("PENDIENTE", "CONFIRMADA")), Medico.id_clinica == clinic,
    )
    finalizada = _sesiones(Cita).with_only_columns(or_(
        SesionTeleconsulta.estado == "FINALIZADA", SesionTeleconsulta.fecha_fin.is_not(None),
    )).correlate(Cita).scalar_subquery()
    stmt = stmt.where(~func.coalesce(finalizada, False))
    if fecha or solo_actual:
        stmt = stmt.where(Cita.fecha_cita == (fecha or now.date()))
    else:
        stmt = stmt.where(or_(Cita.fecha_cita > now.date(), (
            (Cita.fecha_cita == now.date()) & (Cita.hora_fin > now.strftime("%H:%M"))
        )))
    if solo_actual:
        stmt = stmt.where(Cita.hora_inicio <= now.strftime("%H:%M"), Cita.hora_fin > now.strftime("%H:%M"))
    rows = db.scalars(stmt.options(
        joinedload(Cita.paciente), joinedload(Cita.medico).joinedload(Medico.usuario), joinedload(Cita.especialidad),
    ).order_by(Cita.fecha_cita, Cita.hora_inicio, Cita.id_cita).limit(limit)).all()
    return [describir(db, row, role, now) for row in rows]
