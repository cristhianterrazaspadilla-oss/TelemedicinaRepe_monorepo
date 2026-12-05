from datetime import datetime
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.appointments.consultas.availability import modalidad, turnos_agenda
from app.modules.appointments.consultas.service import _medico_en_clinica
from app.modules.appointments.models import Especialidad, HorarioMedico, Medico, MedicoEspecialidad, ServicioMedico
from app.modules.appointments.specialist_search.service import buscar_especialistas
from app.modules.auth.models import Usuario

from .schemas import Preferences

MAX_OPTIONS = 12


def specialties(db: Session, clinic_id: int) -> dict[str, int]:
    rows = db.execute(
        select(Especialidad.nombre, Especialidad.id_especialidad)
        .join(MedicoEspecialidad, MedicoEspecialidad.id_especialidad == Especialidad.id_especialidad)
        .join(Medico, Medico.id_medico == MedicoEspecialidad.id_medico)
        .join(Usuario, Usuario.id_usuario == Medico.id_usuario)
        .join(HorarioMedico, HorarioMedico.id_medico == Medico.id_medico)
        .join(ServicioMedico, ServicioMedico.id_servicio == HorarioMedico.id_servicio)
        .where(Medico.id_clinica == clinic_id, ServicioMedico.id_clinica == clinic_id,
               func.lower(Especialidad.estado) == "activo", func.lower(Medico.estado) == "activo",
               func.lower(Usuario.estado) == "activo", func.lower(HorarioMedico.estado) == "activo",
               func.lower(ServicioMedico.estado) == "activo")
        .distinct().order_by(Especialidad.nombre, Especialidad.id_especialidad)
    )
    return {name: record_id for name, record_id in rows}


def service_mode(service: ServicioMedico) -> str:
    return modalidad(service.modalidad)


def available_slots(
    db: Session, clinic_id: int, prefs: Preferences, catalog: dict[str, int], now: datetime,
) -> list[dict]:
    specialty_id = catalog.get(prefs.especialidad)
    options = []
    page = 1
    while len(options) < MAX_OPTIONS:
        specialists = buscar_especialistas(
            db, tenant_id=clinic_id, especialidad_id=specialty_id,
            fecha_inicio=prefs.fecha, fecha_fin=prefs.fecha, page=page, per_page=20,
        )
        for specialist in specialists.items:
            try:
                _medico_en_clinica(db, specialist.id_medico, clinic_id)
            except HTTPException as exc:
                if exc.status_code != 404:
                    raise
                continue
            specialty = next(
                (item for item in specialist.especialidades if item.id_especialidad == specialty_id),
                specialist.especialidades[0] if specialist.especialidades else None,
            )
            services = {entry.id_servicio: entry for entry in db.scalars(select(ServicioMedico).where(
                ServicioMedico.id_clinica == clinic_id,
                ServicioMedico.id_servicio.in_([entry.id_servicio for entry in specialist.servicios]),
            ))}
            for turn in turnos_agenda(db, tenant_id=clinic_id, id_medico=specialist.id_medico, fecha=prefs.fecha):
                service = services.get(turn.id_servicio)
                if not turn.disponible or service is None:
                    continue
                mode = service_mode(service)
                if mode not in {"PRESENCIAL", "TELECONSULTA"} or prefs.modalidad not in {"CUALQUIERA", mode}:
                    continue
                if prefs.franja not in {"CUALQUIERA", "MANANA" if turn.inicio.hour < 12 else "TARDE"}:
                    continue
                start = datetime.combine(prefs.fecha, turn.inicio, tzinfo=now.tzinfo)
                if start <= now:
                    continue
                options.append({
                    "id": str(uuid4()), "id_medico": specialist.id_medico,
                    "id_servicio": service.id_servicio,
                    "id_especialidad": specialty.id_especialidad if specialty else None,
                    "fecha": prefs.fecha.isoformat(), "hora_inicio": turn.inicio.isoformat(timespec="minutes"),
                    "hora_fin": turn.fin.isoformat(timespec="minutes"), "zona": str(now.tzinfo),
                    "medico": specialist.nombre_completo, "especialidad": specialty.nombre if specialty else None,
                    "servicio": service.nombre, "modalidad": mode, "precio": str(service.costo),
                    "duracion_minutos": service.duracion_minutos,
                })
        if page * specialists.per_page >= specialists.total:
            break
        page += 1
    return sorted(options, key=lambda option: (option["hora_inicio"], option["medico"]))[:MAX_OPTIONS]
