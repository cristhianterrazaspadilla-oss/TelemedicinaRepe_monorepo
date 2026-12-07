"""Presentation of authorized CU15 appointments and entry in CU37."""
import re

from fastapi import HTTPException

from app.modules.communications.service import participante_conectado
from app.modules.communications.teleconsulta_access import acceso_por_cita, ahora_local, listar_virtuales

from .schemas import HelpAction, HelpRecord, HelpResponse, QueryContext, QueryFilters, QuerySelection
from .topics import CONCEPTUAL

SUBJECT = re.compile(r"\b(?:videoconsultas?|videollamadas?|teleconsultas?|consultas? virtual(?:es)?)\b")
ACCESS = re.compile(r"\b(?:entr(?:o|ar|a)|ingresar|ingreso|ingresa|abrir|abro|abre|acceder|accedo|accede|conectar(?:me)?)\b")
PERSONAL = re.compile(r"\b(?:mi|mis|tengo|podre|puedo|proxim[ao]s?|ahora)\b")
READ = re.compile(r"\b(?:tengo|hay|cual|cuales|cuando|horario|que hora|proxim[ao]s?|hoy|manana|ahora)\b")
CURRENT = re.compile(r"\b(?:ahora|en este momento)\b")
DIRECT = re.compile(r"^(?:(?:por favor|quiero|necesito) )?(?:abre|abrir|accede|ingresa)\b")
CHOICE = re.compile(
    r"^(?:(?:quiero|elige|abre|y) )?(?:la |el )?(?:opcion )?"
    r"(primera|primero|segunda|segundo|tercera|tercero|cuarta|cuarto|[1-8])(?: por favor)?[.]?$"
)
ORDINALS = ("primera", "segunda", "tercera", "cuarta")
ACCESS_LABELS = {
    "ANTES_DEL_HORARIO": "Todavía no puedes entrar. La sala se habilita al comenzar el horario de la cita.",
    "FUERA_DE_HORARIO": "La cita está fuera del horario de acceso.",
    "PENDIENTE": "Todavía no puedes entrar. La cita sigue pendiente de confirmación.",
    "NO_DISPONIBLE": "La sala ya no está disponible para esta cita.",
    "FINALIZADA": "La sala de esta cita ya finalizó.",
}


def hint(question: str, previous: QueryContext | None) -> QuerySelection | None:
    if CONCEPTUAL.search(question):
        return None
    continuing = previous and previous.operacion == "videoconsultas"
    opening = bool(ACCESS.search(question))
    named = bool(SUBJECT.search(question))
    if named and ((opening and (PERSONAL.search(question) or DIRECT.search(question))) or
                  (READ.search(question) and not opening)):
        return QuerySelection(operacion="videoconsultas", periodo="ahora"
                              if not opening and CURRENT.search(question) else None)
    if continuing and ((opening and re.match(r"^(?:y )?(?:como entro|como abro|ya puedo|puedo|por donde|abre|abrir)\b", question))
                       or CHOICE.fullmatch(question)):
        return QuerySelection(operacion="videoconsultas")
    if continuing and previous.por_aclarar and re.match(r"^(?:hoy|manana|el \d|\d)", question):
        return QuerySelection(operacion="videoconsultas")
    return None


def _choice(question: str) -> int | None:
    match = CHOICE.fullmatch(question)
    if not match:
        return None
    word = match[1]
    return int(word) - 1 if word.isdecimal() else [name[:-1] for name in ORDINALS].index(word[:-1])


def _summaries(rows, role: str) -> list[HelpRecord]:
    numbered = len(rows) > 1
    return [
        HelpRecord(titulo=f"{f'{i}. ' if numbered else ''}Con {row.medico if role == 'paciente' else row.paciente}",
                   fecha=row.fecha, hora=row.hora_inicio, estado=row.estado, detalle=f"Hasta {row.hora_fin}.")
        for i, row in enumerate(rows, 1)
    ]


def _revalidate(actor, ids):
    rows = []
    for key in ids:
        try:
            rows.append(acceso_por_cita(actor.db, actor.user, actor.clinic, key))
        except HTTPException as exc:
            if exc.status_code not in {403, 404}:
                raise
    return rows


def respond(question, proposal, actor, previous, parse_date, date_prompt):
    now = ahora_local()
    previous = previous if previous and previous.operacion == "videoconsultas" else None
    choice = _choice(question) if previous and len(previous.citas_video) > 1 else None
    opens = bool(ACCESS.search(question)) or bool(choice is not None and previous.elegir_para_acceder)
    continuation = previous and (opens or choice is not None or not SUBJECT.search(question))
    context = (previous.model_copy(deep=True) if continuation else
               QueryContext(operacion="videoconsultas", filtros=QueryFilters()))
    try:
        date = parse_date(question, now.date())
        if date:
            context.filtros.fecha = date
            context.citas_video = []
            context.solo_actual = bool(not opens and CURRENT.search(question))
            context.por_aclarar = []
        elif proposal.periodo in {"fecha", "hoy", "manana"} or context.por_aclarar:
            raise ValueError(date_prompt)
    except ValueError as exc:
        context.por_aclarar = ["fecha"]
        context.citas_video = []
        return HelpResponse(mensaje=str(exc), intencion="aclarar"), context

    ids = context.citas_video
    if choice is not None:
        if choice >= len(ids):
            return HelpResponse(mensaje=f"Elige una opción del 1 al {len(ids)}.", intencion="aclarar"), context
        ids = [ids[choice]]
    if ids and (opens or choice is not None):
        rows = _revalidate(actor, ids)
        if not rows:
            context.citas_video = []
            return HelpResponse(mensaje="Esta videoconsulta ya no está disponible en tu sesión.",
                                intencion="consultar"), context
    else:
        if not opens and proposal.periodo == "ahora":
            context.solo_actual = True
        rows = listar_virtuales(actor.db, actor.user, actor.clinic, fecha=context.filtros.fecha,
                                solo_actual=context.solo_actual, limit=proposal.limite or 4)
    context.citas_video = [row.id_cita for row in rows]
    context.elegir_para_acceder = opens and len(rows) > 1
    records = _summaries(rows, actor.role)
    if not rows:
        period = (f" para el {context.filtros.fecha:%d/%m/%Y}" if context.filtros.fecha
                  else " para este momento" if context.solo_actual else " próximas")
        return HelpResponse(mensaje=f"No encontré videoconsultas{period}. Puedes indicar otra fecha.",
                            intencion="consultar"), context
    if len(rows) > 1:
        return HelpResponse(mensaje="Encontré estas videoconsultas. ¿Cuál quieres consultar? Indica el número de la opción.",
                            intencion="aclarar", registros=records), context
    if not opens:
        return HelpResponse(mensaje="Sí, esta es tu videoconsulta. Hora de Bolivia.",
                            intencion="consultar", registros=records), context

    row = rows[0]
    if row.acceso != "DISPONIBLE":
        return HelpResponse(mensaje=ACCESS_LABELS[row.acceso], intencion="consultar", registros=records), context
    message = "Sí, puedes abrir la cita y entrar a la sala."
    if actor.role == "paciente":
        if participante_conectado(row.id_cita, "DOCTOR"):
            message += " El médico está conectado a esta sala."
        else:
            message += " No hay presencia reciente del médico en esta sala."
    action = HelpAction(tipo="abrir", id=actor.allowed()["videoconsultas"], cita_id=row.id_cita,
                        etiqueta="Abrir videoconsulta")
    return HelpResponse(mensaje=message, intencion="abrir", registros=records, acciones=[action]), context
