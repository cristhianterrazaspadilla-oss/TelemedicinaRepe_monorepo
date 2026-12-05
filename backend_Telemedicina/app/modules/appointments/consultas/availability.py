from dataclasses import dataclass
from datetime import date, time

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.appointments.availability import hora_local, intervalos_ocupados, se_solapan, turnos_servicio
from app.modules.appointments.models import BloqueoAgenda, HorarioMedico, ServicioMedico


@dataclass(frozen=True)
class Turno:
    id_servicio: int
    inicio: time
    fin: time
    disponible: bool


def modalidad(tipo: str) -> str:
    tipo = tipo.strip().upper()
    if tipo in {"TELEMEDICINA", "TELECONSULTA", "VIRTUAL"}:
        return "TELECONSULTA"
    return tipo


def turnos_agenda(
    db: Session, *, tenant_id: int, id_medico: int, fecha: date,
    tipo_consulta: str | None = None, id_servicio: int | None = None,
    excluir_cita: int | None = None,
) -> list[Turno]:
    consulta = (
        select(ServicioMedico)
        .join(HorarioMedico, HorarioMedico.id_servicio == ServicioMedico.id_servicio)
        .where(
            ServicioMedico.id_clinica == tenant_id,
            HorarioMedico.id_medico == id_medico,
            HorarioMedico.dia_semana == fecha.isoweekday(),
            func.lower(HorarioMedico.estado) == "activo",
            func.lower(ServicioMedico.estado) == "activo",
        )
    )
    if id_servicio is not None:
        consulta = consulta.where(ServicioMedico.id_servicio == id_servicio)
    servicios = [
        servicio for servicio in db.scalars(consulta)
        if tipo_consulta is None or modalidad(servicio.modalidad) == modalidad(tipo_consulta)
    ]
    if not servicios:
        return []
    ocupados = intervalos_ocupados(db, id_medico, fecha, excluir_cita=excluir_cita)
    bloqueos = db.scalars(select(BloqueoAgenda).where(
        BloqueoAgenda.id_medico == id_medico,
        BloqueoAgenda.fecha == fecha,
        BloqueoAgenda.id_servicio.in_([servicio.id_servicio for servicio in servicios]),
        func.upper(BloqueoAgenda.estado).in_(("PENDIENTE", "APROBADO")),
    )).all()
    turnos = []
    for servicio in servicios:
        intervalos = ocupados + [
            (bloqueo.hora_inicio, bloqueo.hora_fin)
            for bloqueo in bloqueos if bloqueo.id_servicio == servicio.id_servicio
        ]
        for inicio, fin in turnos_servicio(servicio, fecha):
            libre = not any(se_solapan(inicio, fin, desde, hasta) for desde, hasta in intervalos)
            turnos.append(Turno(servicio.id_servicio, inicio, fin, libre))
    return sorted(turnos, key=lambda turno: (turno.inicio, turno.fin, turno.id_servicio))


def validar_turno(
    db: Session, *, tenant_id: int, id_medico: int, fecha: date | None,
    hora_inicio: str | None, hora_fin: str | None, tipo_consulta: str,
    id_servicio: int | None, excluir_cita: int | None = None,
) -> Turno:
    inicio, fin = hora_local(hora_inicio), hora_local(hora_fin)
    if fecha is None or inicio is None or (hora_fin is not None and (fin is None or fin <= inicio)):
        raise HTTPException(422, "Indica una fecha y un intervalo horario válido")
    candidatos = [
        turno for turno in turnos_agenda(
            db, tenant_id=tenant_id, id_medico=id_medico, fecha=fecha,
            tipo_consulta=tipo_consulta, id_servicio=id_servicio, excluir_cita=excluir_cita,
        )
        if turno.inicio == inicio and (fin is None or turno.fin == fin)
    ]
    if not candidatos:
        raise HTTPException(422, "El horario no corresponde a un turno de la agenda del médico")
    if len(candidatos) > 1:
        raise HTTPException(422, "Selecciona el servicio del turno para reservar")
    turno = candidatos[0]
    if not turno.disponible:
        raise HTTPException(409, "El horario seleccionado ya está ocupado, bloqueado o no se pudo verificar")
    return turno
