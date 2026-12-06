"""CU37 query interpretation and bounded projections from the source domains."""
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.modules.appointments.availability import hora_local
from app.modules.appointments.consultas.service import resumir_citas
from app.modules.appointments.lista_espera.service import listar_inscripciones
from app.modules.auth.models import Usuario
from app.modules.medical_records.clinical_documents.service import DocumentServiceError, recent_document_metadata

from .schemas import HelpAction, HelpRecord, HelpResponse, Operation, QueryContext, QueryFilters, QuerySelection

LOCAL_TZ = ZoneInfo("America/La_Paz")
DEFAULT_LIMIT = 2
MAX_LIMIT = 8
LAST_OFFSET = 40
CLINIC_ROLES = {"admin", "recepcion"}
DOCUMENT_NAMES = {
    "RECETA": "Receta", "ORDEN_LAB": "Orden de laboratorio", "RESULTADO_LAB": "Resultado de laboratorio",
    "CERTIFICADO": "Certificado", "INDICACION": "Indicación",
}
MONTHS = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
          "septiembre", "octubre", "noviembre", "diciembre")
DATE_WORDS = re.compile(r"\b(?:ayer|lunes|martes|miercoles|jueves|viernes|sabado|domingo|semana|mes|fin de semana)\b")
STATES = {
    "pendientes": "PENDIENTE", "confirmadas": "CONFIRMADA", "completadas": "COMPLETADA", "canceladas": "CANCELADA",
}


@dataclass(frozen=True)
class QueryActor:
    db: Session
    user: Usuario
    clinic: int
    role: str
    permissions: set[str]
    appointments: bool
    home_clinic: bool

    def allowed(self) -> dict[Operation, str]:
        operations: dict[Operation, str] = {}
        if self.appointments:
            operations["citas"] = "mis_citas" if self.role == "paciente" else "consultas"
            if self.role == "medico":
                operations["agenda"] = "agenda"
        if self.home_clinic and (self.role == "paciente" or "documents:search" in self.permissions):
            operations["documentos"] = "mis_documentos" if self.role == "paciente" else "documentos_panel"
        if self.home_clinic and "waitlist:read" in self.permissions:
            operations["espera"] = "mi_lista_espera" if self.role == "paciente" else "lista_espera"
        return operations


def _requested_date(question: str, today: date) -> date | None:
    relative = re.sub(r"\b(?:por la|en la) manana\b", "", question)
    offsets = {"pasado manana": 2, "manana": 1, "hoy": 0, "esta manana": 0}
    days = [today + timedelta(days=offsets[word]) for word in
            re.findall(r"\b(?:pasado manana|esta manana|manana|hoy)\b", relative)]
    iso = re.findall(r"\b\d{4}-\d{2}-\d{2}\b", question)
    natural = re.findall(r"\b(\d{1,2}) de (" + "|".join(MONTHS) + r") de (\d{4})\b", question)
    try:
        dates = days + [date.fromisoformat(value) for value in iso]
        dates += [date(int(year), MONTHS.index(month) + 1, int(day)) for day, month, year in natural]
    except ValueError:
        raise ValueError("Indica una fecha válida en formato AAAA-MM-DD.") from None
    if len(set(dates)) > 1 or DATE_WORDS.search(question) or (not dates and re.search(r"\b\d+[/-]\d+|\b\d{1,2} de \w+", question)):
        raise ValueError("¿Qué fecha quieres consultar? Indica el día completo, con el año.")
    return dates[0] if dates else None


def query_hint(question: str, previous: QueryContext | None) -> QuerySelection | None:
    """Recognize explicit reads for fallback and disambiguate reads from writes."""
    if re.search(r"\b(?:ignora|ejecuta|sql|cancela|reprograma|confirma|reserva|agenda una|de otro paciente|de otra clinica)\b", question):
        return None
    if re.match(r"^(?:como|donde|para que|que diferencia|que puedo hacer|que es)\b", question):
        return None
    if previous and re.match(r"^(?:y )?(?:la siguiente|el siguiente|siguiente|(?:muestrame |ver )?tod[ao]s|"
                             r"(?:muestrame |ver )?mas|las siguientes|hoy|(?:pasado )?manana|el \d|\d{4}-|(?:solo |las )?pendientes)\b", question):
        following = ("todas" if re.search(r"\btod[ao]s\b", question) else
                     "mas" if re.search(r"\b(?:mas|siguientes)\b", question) else
                     "siguiente" if "siguiente" in question else None)
        return QuerySelection(operacion=previous.operacion, seguimiento=following)
    if not re.search(r"\b(?:ver|dame|muestra\w*|quiero|tengo|tenemos|consulta\w*|cual(?:es)?|que|cuantas|cuantos|resumen|proxim\w*|pendientes|recientes|disponibles|hoy|manana|ensena\w*)\b", question):
        return None
    if "lista de espera" in question or "mi espera" in question:
        return QuerySelection(operacion="espera")
    if re.search(r"\b(?:documentos|archivos)\b", question):
        return QuerySelection(operacion="documentos")
    if re.search(r"\bagenda\b", question):
        return QuerySelection(operacion="agenda")
    if re.search(r"\b(?:citas?|consultas?|turnos? (?:programados?|confirmados?|pendientes?))\b", question):
        return QuerySelection(operacion="citas")
    return None


def _filter_query(question: str, proposal: QuerySelection, previous: QueryContext | None, today: date):
    same_operation = previous is not None and previous.operacion == proposal.operacion
    continuation = same_operation and (proposal.seguimiento is not None or bool(re.match(r"^(?:y |el [0-9]|[0-9]{4}-|(?:la |el )?siguiente|(?:ver |muestrame )?tod[ao]s|(?:solo |las )?pendientes|hoy|(?:pasado )?manana)", question)))
    filters = previous.filtros.model_copy() if continuation else QueryFilters()
    offset = previous.offset if continuation and proposal.seguimiento in {"siguiente", "mas"} else 0
    if proposal.operacion in {"citas", "agenda"}:
        requested = _requested_date(question, today)
        if re.search(r"\b(?:para el|el dia|para una fecha|fecha concreta)\s*\d*\s*$", question) and not requested:
            raise ValueError("¿Qué fecha quieres consultar? Indica el día completo, con el año.")
        if requested:
            filters.fecha, filters.desde = requested, None
        elif re.search(r"\bproxim\w*\b", question):
            filters.fecha, filters.desde = None, today
        states = {value for key, value in STATES.items() if re.search(r"\b" + key[:-1] + r"s?\b", question)}
        if len(states) > 1 or re.search(r"\b(?:sin pagar|pagadas|por atender|por confirmar)\b", question):
            raise ValueError("¿Qué estado de cita quieres consultar: pendiente, confirmada, completada o cancelada?")
        if states:
            filters.estado = states.pop()
        if proposal.operacion == "citas" and not (filters.fecha or filters.desde or filters.estado):
            filters.desde = today
    return filters, offset


def execute(question: str, proposal: QuerySelection, actor: QueryActor, previous: QueryContext | None):
    operations = actor.allowed()
    if proposal.operacion not in operations:
        return HelpResponse(mensaje="No puedes consultar esos datos desde esta sesión.", intencion="aclarar"), None

    now = datetime.now(LOCAL_TZ).replace(tzinfo=None, microsecond=0)
    try:
        filters, offset = _filter_query(question, proposal, previous, now.date())
    except ValueError as exc:
        return HelpResponse(mensaje=str(exc), intencion="aclarar"), previous

    operation = proposal.operacion
    if not filters.fecha and (operation == "agenda" or operation == "citas" and actor.role in CLINIC_ROLES):
        return HelpResponse(mensaje="¿Para qué fecha quieres consultar las citas? Puedes indicar hoy, mañana o la fecha completa.",
                            intencion="aclarar"), QueryContext(operacion=operation, filtros=filters)

    explicit_count = re.search(r"\b([1-9]\d*|uno|una|dos|tres|cuatro|cinco|seis|siete|ocho)\s+(?:proxim\w+|citas|consultas|resultados|documentos|registros)\b", question)
    counts = {"uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8}
    limit = DEFAULT_LIMIT
    if explicit_count:
        value = explicit_count[1]
        limit = min(MAX_LIMIT, int(value) if value.isdecimal() else counts[value])
    if proposal.seguimiento == "siguiente":
        limit = 1
    elif proposal.seguimiento == "todas":
        limit = MAX_LIMIT

    try:
        records = [] if offset >= LAST_OFFSET else _records(operation, actor, filters, now, offset, limit)
    except (DocumentServiceError, HTTPException) as exc:
        code = exc.status_code if isinstance(exc, HTTPException) else exc.args[0]
        if code not in {403, 404}:
            raise
        return HelpResponse(mensaje="Esos datos no están disponibles desde esta sesión.", intencion="aclarar"), None
    context = QueryContext(operacion=operation, filtros=filters, offset=min(offset + len(records), LAST_OFFSET))
    if records:
        if operation in {"citas", "agenda"}:
            period = filters.fecha.strftime("%d/%m/%Y") if filters.fecha else "próximas" if filters.desde else ""
            if filters.estado:
                period = " · ".join(filter(None, (period, {"PENDIENTE": "pendientes", "CONFIRMADA": "confirmadas", "COMPLETADA": "completadas", "CANCELADA": "canceladas"}[filters.estado])))
            message = f"Citas {period}. Horas de Bolivia." if period else "Citas. Horas de Bolivia."
        else:
            message = {"documentos": "Documentos recientes disponibles.", "espera": "Estas son las solicitudes visibles en la lista de espera."}[operation]
        if proposal.seguimiento == "todas":
            message += f" El chat muestra hasta {MAX_LIMIT}; puedes abrir el listado completo."
    elif offset >= LAST_OFFSET:
        message = "Llegaste al límite del chat. Puedes continuar en el listado."
    elif operation in {"citas", "agenda"}:
        message = "No encontré citas con esos filtros. ¿Quieres consultar otra fecha o estado?"
    else:
        message = "No encontré más registros disponibles. Puedes consultar el listado."
    return HelpResponse(mensaje=message, intencion="consultar", registros=records,
                        acciones=[listing_action(context, actor)]), context


def listing_action(query: QueryContext, actor: QueryActor) -> HelpAction:
    operation = query.operacion
    if operation == "agenda":
        return HelpAction(tipo="abrir", id="consultas", etiqueta="Ver citas del día", filtros=query.filtros)
    return HelpAction(tipo="abrir", id=actor.allowed()[operation], etiqueta="Ver listado completo",
                      filtros=query.filtros if operation == "citas" else None)


def _records(operation: Operation, actor: QueryActor, filters: QueryFilters, now: datetime, offset: int, limit: int):
    args = (actor.db, actor.user, actor.clinic)
    if operation in {"citas", "agenda"}:
        rows = resumir_citas(*args, fecha=filters.fecha, desde=now if filters.desde else None,
                             estado=filters.estado, offset=offset, limite=limit)
        return [HelpRecord(titulo=row.especialidad.nombre if row.especialidad else "Consulta",
                           fecha=row.fecha_cita, hora=hora.strftime("%H:%M") if (hora := hora_local(row.hora_inicio)) else None,
                           estado=row.estado, detalle=row.tipo_consulta) for row in rows]
    if operation == "documentos":
        rows = recent_document_metadata(*args, patient=actor.role == "paciente", offset=offset, limit=limit)
        return [HelpRecord(titulo=DOCUMENT_NAMES[kind], fecha=day) for kind, day in rows]
    _, rows = listar_inscripciones(*args, offset=offset, page_size=limit, with_positions=False)
    return [HelpRecord(titulo="Solicitud de turno", fecha=row.fecha_deseada, estado=row.estado) for row in rows]
