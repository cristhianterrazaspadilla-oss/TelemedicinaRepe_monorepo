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

from . import video
from .topics import CONCEPTUAL, NEXT_STEP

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
STATES = {"pendient": "PENDIENTE", "confirmad": "CONFIRMADA", "completad": "COMPLETADA", "cancelad": "CANCELADA"}
STATE_WORD = r"\b(pendient|confirmad|completad|cancelad)(?:e|a|o)s?\b"
DATE_FRAGMENT = (
    r"\b(?:hoy|(?:pasado |esta )?manana|ayer|lunes|martes|miercoles|jueves|viernes|sabado|domingo"
    r"|\d{4}-\d{2}-\d{2}|\d+[/-]\d+(?:[/-]\d+)?|\d{1,2} de [a-z]+(?: de \d{4})?)\b"
)
WRITE_OR_FOREIGN = re.compile(
    r"\b(?:ignora|ejecuta|sql|cancel(?:a(?:r|me)?|e[n]?|o)|anul(?:a(?:r|me)?|e[n]?|o)|reprogram\w*|"
    r"confirm(?:a(?:r|me)?|e[n]?|o)|reserv(?:a(?:r|me)?|e[n]?|o)|agenda una|agendar|"
    r"mueve|mover|cambia(?:r|me)?|elimina(?:r|me)?|borra(?:r|me)?|quita(?:r|me)?|"
    r"paga(?:me)?|cobra(?:r|me)?|envia(?:r|me)?|(?:quiero|necesito|puedes|podrias) pagar|"
    r"de otr[oa] (?:paciente|usuario|persona|clinica))\b"
)
PAYMENT = re.compile(r"\b(?:pago|pagos|pagad[ao]s?|sin pagar|por pagar|por atender|por confirmar)\b")
NEGATED_STATE = re.compile(
    r"\b(?:no|ni|excepto|salvo|sin|exclu\w*|distint[ao]s? de)\b(?:[ \t]+\w+){0,5}[ \t]+" + STATE_WORD
)
GUIDANCE = re.compile(r"^(?:como|donde|para que|que diferencia|que puedo hacer|que es)\b")
EXPLICIT_GUIDANCE = re.compile(
    r"^(?:para que|que diferencia|que puedo hacer|que es)\b|"
    r"\b(?:como|donde)\s+(?:puedo\s+)?(?:entro|entrar|consulto|consultar|veo|ver|accedo|acceder|"
    r"abro|abrir|encuentro|encontrar|uso|usar|utilizo|utilizar|genero|generar)\b"
)
PAGING = re.compile(r"^(?:y )?(?:(?:la|el) siguiente|siguiente|las siguientes|(?:muestrame |ver )?(?:tod[ao]s|mas))\b")
DATE_PROMPT = "¿Qué fecha quieres consultar? Indica el día completo, con el año."
STATE_PROMPT = "¿Qué estado de cita quieres consultar: pendiente, confirmada, completada o cancelada?"
CLARIFICATION_PROMPTS = {"fecha": DATE_PROMPT, "estado": STATE_PROMPT}
STATE_LABELS = {
    "PENDIENTE": "pendiente", "CONFIRMADA": "confirmada", "COMPLETADA": "completada", "CANCELADA": "cancelada",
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
            if self.role in {"medico", "paciente"}:
                operations["videoconsultas"] = f"teleconsulta_{self.role}"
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
    partial_date = re.search(r"\b\d{1,2}/\d{1,2}\b", question)
    if len(set(dates)) > 1 or DATE_WORDS.search(question) or partial_date or (
        not dates and re.search(r"\b\d+[/-]\d+|\b\d{1,2} de \w+", question)
    ):
        raise ValueError("¿Qué fecha quieres consultar? Indica el día completo, con el año.")
    return dates[0] if dates else None


def allows_query(question: str) -> bool:
    return not (WRITE_OR_FOREIGN.search(question) or EXPLICIT_GUIDANCE.match(question)
                or CONCEPTUAL.search(question) or NEXT_STEP.match(question))


def _fragment_text(question: str) -> str:
    return re.sub(r",?\s+por favor$", "", question.rstrip(" ."))


def query_fragment(question: str) -> bool:
    fragment = _fragment_text(question)
    if PAGING.fullmatch(fragment):
        return True
    fragment = re.sub(r"^(?:y |para |el |solo |solamente |las |los )+", "", fragment)
    return bool(re.fullmatch(r"(?:" + DATE_FRAGMENT + "|" + STATE_WORD + r")", fragment))


def query_hint(question: str, previous: QueryContext | None) -> QuerySelection | None:
    """Recognize explicit reads and replies with an established operation."""
    if not allows_query(question) or GUIDANCE.match(question):
        return None
    if previous and query_fragment(question):
        following = None
        if PAGING.fullmatch(_fragment_text(question)):
            following = ("todas" if re.search(r"\btod[ao]s\b", question) else
                         "mas" if re.search(r"\b(?:mas|siguientes)\b", question) else "siguiente")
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
    continuation = previous and previous.operacion == proposal.operacion and query_fragment(question)
    context = (previous.model_copy(deep=True) if continuation else
               QueryContext(operacion=proposal.operacion, filtros=QueryFilters()))
    if proposal.seguimiento not in {"siguiente", "mas"}:
        context.offset = 0
    if proposal.operacion not in {"citas", "agenda"}:
        return context, None

    filters = context.filtros
    unresolved = set(context.por_aclarar)
    issues = CLARIFICATION_PROMPTS.copy()
    try:
        requested = _requested_date(question, today)
        if requested:
            filters.fecha, filters.desde = requested, None
            unresolved.discard("fecha")
        elif re.search(r"\bproxim\w*\b", question):
            filters.fecha, filters.desde = None, today
            unresolved.discard("fecha")
        elif (
            re.search(r"\b(?:(?:para el|el dia|para una fecha|fecha concreta)\s*\d*|el\s+\d{1,2})\s*$", question)
            or proposal.periodo in {"fecha", "hoy", "manana"} and not filters.fecha
        ):
            unresolved.add("fecha")
    except ValueError as exc:
        unresolved.add("fecha")
        issues["fecha"] = str(exc)
    if "fecha" in unresolved:
        filters.fecha, filters.desde = None, None

    states = {STATES[key] for key in re.findall(STATE_WORD, question)}
    if PAYMENT.search(question):
        unresolved.add("estado")
        issues["estado"] = "El estado del pago es independiente del estado de la cita. " + STATE_PROMPT
    elif states and (len(states) > 1 or NEGATED_STATE.search(question)):
        unresolved.add("estado")
        issues["estado"] = "Elige un solo estado de cita para incluir. " + STATE_PROMPT
    elif states:
        filters.estado = states.pop()
        unresolved.discard("estado")
    elif proposal.estado and proposal.estado != filters.estado:
        unresolved.add("estado")
    if "estado" in unresolved:
        filters.estado = None

    context.por_aclarar = [field for field in ("fecha", "estado") if field in unresolved]
    if context.por_aclarar:
        context.offset = 0
        return context, issues[context.por_aclarar[0]]

    if proposal.operacion == "citas" and not (filters.fecha or filters.desde or filters.estado):
        filters.desde = today
    return context, None


def _appointment_scope(filters: QueryFilters) -> str:
    state = STATE_LABELS.get(filters.estado)
    status = f"con estado «{state}»" if state else "en todos los estados"
    if filters.fecha:
        return f"para el {filters.fecha:%d/%m/%Y} {status}"
    if filters.desde:
        status = status if state else "con estado pendiente o confirmada"
        return f"desde el {filters.desde:%d/%m/%Y} {status}"
    return status


def execute(question: str, proposal: QuerySelection, actor: QueryActor, previous: QueryContext | None):
    operations = actor.allowed()
    if proposal.operacion not in operations:
        return HelpResponse(mensaje="No puedes consultar esos datos desde esta sesión.", intencion="aclarar"), None

    if proposal.operacion == "videoconsultas":
        return video.respond(question, proposal, actor, previous, _requested_date, DATE_PROMPT)

    now = datetime.now(LOCAL_TZ).replace(tzinfo=None, microsecond=0)
    context, clarification = _filter_query(question, proposal, previous, now.date())
    if clarification:
        return HelpResponse(mensaje=clarification, intencion="aclarar"), context

    operation, filters, offset = context.operacion, context.filtros, context.offset
    if not filters.fecha and (operation == "agenda" or operation == "citas" and actor.role in CLINIC_ROLES):
        context.por_aclarar = ["fecha"]
        return HelpResponse(mensaje="¿Para qué fecha quieres consultar las citas? Puedes indicar hoy, mañana o la fecha completa.",
                            intencion="aclarar"), context

    explicit_count = re.search(r"\b([1-9]\d*|uno|una|dos|tres|cuatro|cinco|seis|siete|ocho)\s+(?:proxim\w+|citas|consultas|resultados|documentos|registros)\b", question)
    counts = {"uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8}
    limit = proposal.limite or DEFAULT_LIMIT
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
    context.offset = min(offset + len(records), LAST_OFFSET)
    if records:
        if operation in {"citas", "agenda"}:
            period = filters.fecha.strftime("%d/%m/%Y") if filters.fecha else "próximas" if filters.desde else ""
            if filters.estado:
                period = " · ".join(filter(None, (period, f"{STATE_LABELS[filters.estado]}s")))
            message = f"Citas {period}. Horas de Bolivia." if period else "Citas. Horas de Bolivia."
        else:
            message = {"documentos": "Documentos recientes disponibles.", "espera": "Estas son las solicitudes visibles en la lista de espera."}[operation]
        if proposal.seguimiento == "todas":
            message += f" El chat muestra hasta {MAX_LIMIT}; puedes abrir el listado completo."
    elif offset >= LAST_OFFSET:
        scope = f" de citas {_appointment_scope(filters)}" if operation in {"citas", "agenda"} else ""
        message = f"Llegaste al límite del chat. Puedes continuar en el listado{scope}."
    elif operation in {"citas", "agenda"}:
        outcome = "No hay más citas" if offset else "No encontré citas"
        message = f"{outcome} {_appointment_scope(filters)}. Puedes abrir el listado o indicar otra fecha."
    else:
        outcome = "No hay más registros" if offset else "No encontré registros"
        message = f"{outcome} para esta consulta. Puedes abrir el listado."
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
