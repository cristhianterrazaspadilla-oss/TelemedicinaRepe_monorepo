from datetime import date, datetime, time, timedelta, timezone
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.conversational_ai import normalized
from app.modules.appointments.consultas.schemas import CitaCreate
from app.modules.appointments.consultas.service import crear_cita
from app.modules.appointments.models import Cita, Especialidad, MedicoEspecialidad, ServicioMedico
from app.modules.auth.models import SesionActiva

from .availability import available_slots, service_mode, specialties
from .dependencies import BookingActor
from .models import BookingConversation
from .preferences import parse_message
from .schemas import BookingResponse, Interpretation, Preferences, Receipt

CONVERSATION_TTL = timedelta(minutes=30)
PROPOSAL_TTL = timedelta(minutes=5)
RECEIPT_TTL = timedelta(hours=24)
PREFERENCE_LABELS = {"especialidad": "especialidad", "fecha": "fecha",
                     "franja": "franja horaria", "modalidad": "modalidad"}


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def local_now() -> datetime:
    return now_utc().astimezone(ZoneInfo(settings.AI_BOOKING_TIMEZONE))


def _active_session(db: Session, actor: BookingActor) -> None:
    if db.scalar(select(SesionActiva.jti).where(
        SesionActiva.jti == actor.jti, SesionActiva.id_usuario == actor.user.id_usuario,
        SesionActiva.id_clinica == actor.clinic_id, SesionActiva.revocada_en.is_(None),
    ).with_for_update()) is None:
        raise HTTPException(401, "La sesión dejó de estar activa")


def _owned(
    db: Session, actor: BookingActor, conversation_id: UUID, *, lock: bool = False,
) -> BookingConversation:
    statement = select(BookingConversation).where(
        BookingConversation.id == str(conversation_id), BookingConversation.id_usuario == actor.user.id_usuario,
        BookingConversation.id_clinica == actor.clinic_id, BookingConversation.sesion_jti == actor.jti,
    )
    row = db.scalar(statement.with_for_update() if lock else statement)
    if row is None:
        raise HTTPException(404, "Conversación no encontrada")
    if not row.activa or row.vigente_hasta <= now_utc():
        raise HTTPException(409, "La conversación terminó. Inicia otra para reservar.")
    return row


def _editable(db: Session, actor: BookingActor, conversation_id: UUID, revision: int) -> BookingConversation:
    row = _owned(db, actor, conversation_id, lock=True)
    if row.revision != revision or row.resultado:
        raise HTTPException(409, "La conversación cambió. Actualiza sus datos antes de continuar.")
    return row


def _view(
    row: BookingConversation, catalog: dict, message: str, source: str = "agenda",
    interpretation: Interpretation | None = None,
) -> BookingResponse:
    proposal = row.propuesta
    if proposal and datetime.fromisoformat(proposal["vence"]) <= now_utc():
        proposal = None
    state = "RECOPILANDO"
    if row.resultado:
        state = "REGISTRADA"
    elif proposal:
        state = "PROPUESTA"
    elif row.opciones:
        state = "OPCIONES"
    return BookingResponse(
        id=row.id, revision=row.revision, estado=state, preferencias=row.preferencias, especialidades=list(catalog),
        opciones=row.opciones, propuesta=proposal, resultado=row.resultado, mensaje=message, fuente=source,
        interpretacion=interpretation,
    )


def open_conversation(db: Session, actor: BookingActor) -> BookingResponse:
    _active_session(db, actor)
    user_id = actor.user.id_usuario
    now = now_utc()
    db.execute(delete(BookingConversation).where(
        BookingConversation.id_usuario == user_id, BookingConversation.vigente_hasta <= now,
    ))
    db.execute(update(BookingConversation).where(
        BookingConversation.id_usuario == user_id, BookingConversation.sesion_jti == actor.jti,
        BookingConversation.activa.is_(True),
    ).values(activa=False, opciones=[]))
    row = BookingConversation(
        id=str(uuid4()), id_usuario=user_id, id_clinica=actor.clinic_id, sesion_jti=actor.jti,
        vigente_hasta=now + CONVERSATION_TTL, activa=True, revision=0,
        preferencias={}, opciones=[], propuesta=None, resultado=None,
    )
    db.add(row)
    response = _view(row, specialties(db, actor.clinic_id),
                     "¿Qué especialidad, fecha, franja y modalidad prefieres?")
    db.commit()
    return response


def read_conversation(db: Session, actor: BookingActor, conversation_id: UUID) -> BookingResponse:
    row = _owned(db, actor, conversation_id)
    return _view(row, specialties(db, actor.clinic_id), "Conversación actualizada.")


def close_conversation(db: Session, actor: BookingActor, conversation_id: UUID) -> None:
    row = _owned(db, actor, conversation_id, lock=True)
    row.activa = False
    row.opciones = []
    if not row.resultado:
        row.propuesta = None
    db.commit()


def _refresh(
    db: Session, row: BookingConversation, preferences: Preferences, catalog: dict[str, int],
    *, source: str, interpretation: Interpretation | None = None, clarify: tuple[str, ...] = (),
) -> BookingResponse:
    now = local_now()
    if preferences.especialidad and preferences.especialidad != "CUALQUIERA":
        preferences.especialidad = next(
            (name for name in catalog if normalized(name) == normalized(preferences.especialidad)), None,
        )
    invalid_date = preferences.fecha and not (now.date() <= preferences.fecha <= now.date() + timedelta(days=90))
    if invalid_date:
        preferences.fecha = None
    row.preferencias = preferences.model_dump(mode="json", exclude_none=True)
    row.revision += 1
    row.propuesta = None
    row.opciones = []
    row.vigente_hasta = now_utc() + CONVERSATION_TTL
    missing = [label for field, label in PREFERENCE_LABELS.items() if not getattr(preferences, field)]
    if invalid_date:
        message = f"Elige una fecha entre {now.date().isoformat()} y {(now.date() + timedelta(days=90)).isoformat()}."
    elif clarify:
        fields = [PREFERENCE_LABELS[field] for field in clarify if field in PREFERENCE_LABELS]
        message = (f"Aclara estos datos: {', '.join(fields)}." if fields
                   else "No pude resolver ese cambio. Revisa los datos en Elegir preferencias.")
        if "fecha" in clarify:
            message += " Escribe el día, mes y año o usa el selector de fecha."
    elif missing:
        message = f"Para buscar turnos, indica {', '.join(missing)}."
    else:
        row.opciones = available_slots(db, row.id_clinica, preferences, catalog, now)
        message = ("Elige un servicio y un horario para revisar el resumen."
                   if row.opciones else "No hay turnos para esas preferencias. Puedes cambiar la fecha, franja o modalidad.")
    if interpretation == "respaldo":
        message = ("El asistente de IA no pudo interpretar el mensaje. Conservé los datos que pude reconocer; "
                   "puedes revisarlos en Elegir preferencias. " + message)
    response = _view(row, catalog, message, source, interpretation)
    db.commit()
    return response


def message(
    db: Session, actor: BookingActor, conversation_id: UUID, revision: int, text: str,
) -> BookingResponse:
    row = _owned(db, actor, conversation_id)
    catalog = specialties(db, actor.clinic_id)
    if row.resultado:
        return _view(row, catalog, "La cita ya está registrada.")
    # La llamada externa no mantiene una transacción abierta ni un bloqueo de conversación.
    db.rollback()
    parsed = parse_message(text, catalog, local_now().date())
    row = _editable(db, actor, conversation_id, revision)
    values = parsed.preferences.model_dump(exclude_none=True)
    if not values and not parsed.clarify:
        prompt = ("Revisa el resumen y pulsa Confirmar reserva para registrar la cita."
                  if row.propuesta else "No pude interpretar el mensaje. Revisa o completa los datos en Elegir preferencias.")
        return _view(row, catalog, prompt, "estatica", "aclaracion")
    retained = {field: value for field, value in row.preferencias.items() if field not in parsed.clarify}
    preferences = Preferences.model_validate({**retained, **values})
    source = "gemini" if parsed.interpretation == "validada" else "estatica"
    return _refresh(db, row, preferences, catalog, source=source,
                    interpretation=parsed.interpretation, clarify=parsed.clarify)


def search(
    db: Session, actor: BookingActor, conversation_id: UUID, revision: int, preferences: Preferences,
) -> BookingResponse:
    row = _editable(db, actor, conversation_id, revision)
    return _refresh(db, row, preferences, specialties(db, actor.clinic_id), source="agenda")


def propose(
    db: Session, actor: BookingActor, conversation_id: UUID, revision: int, option_id: UUID,
) -> BookingResponse:
    row = _editable(db, actor, conversation_id, revision)
    option = next((candidate for candidate in row.opciones if candidate["id"] == str(option_id)), None)
    if option is None:
        raise HTTPException(409, "El horario ya no pertenece a la búsqueda vigente.")
    row.propuesta = {"id": str(uuid4()), "turno": option, "vence": (now_utc() + PROPOSAL_TTL).isoformat()}
    row.revision += 1
    row.vigente_hasta = now_utc() + CONVERSATION_TTL
    response = _view(row, specialties(db, actor.clinic_id), "Revisa los datos antes de confirmar la reserva.")
    db.commit()
    return response


def _revalidate_quote(db: Session, clinic_id: int, option: dict) -> None:
    service = db.scalar(select(ServicioMedico).where(
        ServicioMedico.id_servicio == option["id_servicio"], ServicioMedico.id_clinica == clinic_id,
        func.lower(ServicioMedico.estado) == "activo",
    ).with_for_update(read=True))
    if service is None or (
        service.nombre, str(service.costo), service.duracion_minutos, service_mode(service),
    ) != (option["servicio"], option["precio"], option["duracion_minutos"], option["modalidad"]):
        raise HTTPException(409, "El servicio cambió. Actualiza los horarios y revisa el nuevo resumen.")
    if option["id_especialidad"] is not None and not db.scalar(
        select(Especialidad.id_especialidad)
        .join(MedicoEspecialidad, MedicoEspecialidad.id_especialidad == Especialidad.id_especialidad)
        .where(Especialidad.id_especialidad == option["id_especialidad"],
               Especialidad.nombre == option["especialidad"], func.lower(Especialidad.estado) == "activo",
               MedicoEspecialidad.id_medico == option["id_medico"]).with_for_update(read=True)
    ):
        raise HTTPException(409, "La especialidad cambió. Actualiza los horarios.")


def confirm(db: Session, actor: BookingActor, conversation_id: UUID, proposal_id: UUID) -> Receipt:
    _active_session(db, actor)
    row = _owned(db, actor, conversation_id, lock=True)
    proposal = row.propuesta
    if not proposal or proposal["id"] != str(proposal_id):
        raise HTTPException(409, "Confirma únicamente la propuesta vigente.")
    if row.resultado:
        return Receipt.model_validate(row.resultado)
    if datetime.fromisoformat(proposal["vence"]) <= now_utc():
        raise HTTPException(409, "La propuesta venció. Actualiza los horarios.")
    option = proposal["turno"]
    day = date.fromisoformat(option["fecha"])
    now = local_now()
    if option["zona"] != str(now.tzinfo) or datetime.combine(
        day, time.fromisoformat(option["hora_inicio"]), tzinfo=now.tzinfo,
    ) <= now:
        raise HTTPException(409, "El horario de la propuesta cambió. Actualiza la disponibilidad.")
    _revalidate_quote(db, actor.clinic_id, option)

    def store_receipt(appointment: Cita) -> None:
        row.resultado = Receipt(id_cita=appointment.id_cita, estado=appointment.estado).model_dump()
        row.opciones = []
        row.vigente_hasta = now_utc() + RECEIPT_TTL

    try:
        crear_cita(db, CitaCreate(
            id_paciente=actor.patient_id, id_medico=option["id_medico"],
            id_especialidad=option["id_especialidad"], id_servicio=option["id_servicio"],
            fecha_cita=day, hora_inicio=option["hora_inicio"], hora_fin=option["hora_fin"],
            tipo_consulta=option["modalidad"] if option["modalidad"] == "PRESENCIAL" else "TELEMEDICINA",
        ), tenant_id=actor.clinic_id, current_user=actor.user, antes_de_confirmar=store_receipt)
    except HTTPException as exc:
        if exc.status_code in (404, 422):
            raise HTTPException(409, "El horario ya no es válido. Actualiza la disponibilidad.") from exc
        raise
    return Receipt.model_validate(row.resultado)
