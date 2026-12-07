"""Presentation of authorized CU15 access in CU37."""
import re

from app.modules.communications.teleconsulta_access import ahora_local, listar_virtuales

from .schemas import HelpAction, HelpRecord, HelpResponse, QueryContext, QueryFilters, QuerySelection
from .topics import CONCEPTUAL

SUBJECT = re.compile(r"\b(?:videoconsultas?|videollamadas?|teleconsultas?|consultas? virtual(?:es)?)\b")
ACCESS = re.compile(r"\b(?:entr(?:o|ar)|ingresar|ingreso|abrir|abro|acceder|accedo|conectar(?:me)?)\b")
PERSONAL = re.compile(r"\b(?:mi|mis|tengo|podre|puedo|proxim[ao]s?|ahora)\b")
READ = re.compile(r"\b(?:tengo|cual|cuales|cuando|horario|que hora|proxim[ao]s?|hoy|manana|ahora)\b")
CURRENT = re.compile(r"\b(?:ahora|ya puedo|en este momento)\b")

ACCESS_LABELS = {
    "DISPONIBLE": "Dentro del horario de acceso.",
    "ANTES_DEL_HORARIO": "El acceso se habilita al comenzar el horario.",
    "FUERA_DE_HORARIO": "La cita está fuera del horario de acceso.",
    "PENDIENTE": "La cita sigue pendiente de confirmación.",
    "NO_DISPONIBLE": "La sala no está disponible.",
    "FINALIZADA": "La sala ya finalizó.",
}


def hint(question: str, previous: QueryContext | None) -> QuerySelection | None:
    if CONCEPTUAL.search(question):
        return None
    continuing = previous and previous.operacion == "videoconsultas"
    opening = bool(ACCESS.search(question))
    named = bool(SUBJECT.search(question))
    if named and ((opening and PERSONAL.search(question)) or (READ.search(question) and not opening)):
        return QuerySelection(operacion="videoconsultas", periodo="ahora" if CURRENT.search(question) else None)
    if continuing and opening and not re.search(r"\b(?:listado|documentos|agenda|laboratorio|reportes)\b", question):
        return QuerySelection(operacion="videoconsultas")
    if continuing and previous.por_aclarar and re.match(r"^(?:hoy|ma[nñ]ana|el \d|\d)", question):
        return QuerySelection(operacion="videoconsultas")
    return None


def respond(question, proposal, actor, previous, parse_date, date_prompt):
    now = ahora_local()
    continuing = bool(previous and previous.operacion == "videoconsultas" and not SUBJECT.search(question))
    context = (previous.model_copy(deep=True) if continuing else
               QueryContext(operacion="videoconsultas", filtros=QueryFilters()))
    if proposal.periodo == "ahora" or CURRENT.search(question):
        context.solo_actual = True
        context.filtros.fecha = None
    try:
        date = parse_date(question, now.date())
        if date:
            context.filtros.fecha = date
            context.solo_actual = bool(CURRENT.search(question))
            context.por_aclarar = []
        elif proposal.periodo in {"fecha", "hoy", "manana"} or context.por_aclarar:
            raise ValueError(date_prompt)
    except ValueError as exc:
        context.por_aclarar = ["fecha"]
        return HelpResponse(mensaje=str(exc), intencion="aclarar"), context

    rows = listar_virtuales(actor.db, actor.user, actor.clinic, fecha=context.filtros.fecha,
                            solo_actual=context.solo_actual, limit=proposal.limite or 4)
    records = [HelpRecord(
        titulo=f"Con {row.medico if actor.role == 'paciente' else row.paciente}",
        fecha=row.fecha, hora=row.hora_inicio, estado=row.estado,
        detalle=f"Hasta {row.hora_fin}. {ACCESS_LABELS[row.acceso]}",
    ) for row in rows]
    actions = [HelpAction(
        tipo="abrir", id=actor.allowed()["videoconsultas"], cita_id=row.id_cita,
        etiqueta=f"Abrir cita del {row.fecha:%d/%m/%Y} a las {row.hora_inicio}",
    ) for row in rows if row.fecha and row.hora_inicio]
    if len(actions) > 1:
        message = "Elige la cita virtual que quieres abrir. Horas de Bolivia."
    elif actions:
        message = ("Puedes abrir la cita y volver a comprobar el acceso en su pantalla. "
                   "Abrir la cita desde el chat no inicia la videollamada.")
    else:
        period = (f" para el {context.filtros.fecha:%d/%m/%Y}" if context.filtros.fecha
                  else " para este momento" if context.solo_actual else " próximas")
        message = f"No encontré videoconsultas{period}. Puedes indicar otra fecha."
    return HelpResponse(mensaje=message, intencion="consultar", registros=records, acciones=actions), context
