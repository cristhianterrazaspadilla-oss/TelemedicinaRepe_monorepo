from fastapi import HTTPException

from app.core import conversational_ai
from .catalog import AUTHENTICATED, CATALOG, LAB_GUIDES, STAFF
from .schemas import GuideSelection, HelpRequest, HelpResponse

SCREENS = {
    "inicio": AUTHENTICATED, "panel_admin": frozenset({"admin"}),
    "consultas": STAFF, **{entry.guide.destino: entry.roles for entry in CATALOG},
}


def answer(request: HelpRequest, role: str, permissions: set[str], *, active_doctor: bool = False) -> HelpResponse:
    if request.pantalla not in SCREENS:
        raise HTTPException(422, "Pantalla desconocida")
    available = [entry for entry in CATALOG if role in entry.roles
                 and entry.permissions <= permissions and (not entry.active_doctor or active_doctor)]
    available_ids = {entry.guide.id for entry in available}
    if role not in SCREENS[request.pantalla] or (
        request.pantalla in LAB_GUIDES | {"lista_espera"} and request.pantalla not in available_ids
    ):
        raise HTTPException(403, "Pantalla fuera del contexto autorizado")
    if not request.mensaje:
        available.sort(key=lambda entry: entry.guide.id != request.pantalla)
        return HelpResponse(mensaje="Elige una función para ver los pasos.",
                            guias=[e.guide for e in available[:3]], fuente="estatica")
    question = conversational_ai.normalized(request.mensaje)
    if request.pantalla in LAB_GUIDES and question.rstrip(" ?¿.!") in {"mediciones", "evolucion"}:
        question = question.rstrip(" ?¿.!") + " de laboratorio"
    matches = {
        entry.guide.id: (entry, [t for t in entry.terms if conversational_ai.contains_phrase(question, t)])
        for entry in available
    }
    candidates = {key: value for key, value in matches.items() if value[1]}
    if not candidates:
        return HelpResponse(mensaje="No encuentro una guía verificada para esa consulta. Indica la función o la pantalla.",
                            guias=[], fuente="estatica")
    on_screen = request.pantalla in candidates
    if len(candidates) > 1 and (not on_screen or len(LAB_GUIDES.intersection(candidates)) > 1):
        return HelpResponse(mensaje="¿A cuál de estas funciones te refieres?",
                            guias=[e.guide for e, _ in list(candidates.values())[:3]], fuente="estatica")
    if on_screen:
        candidates = {request.pantalla: candidates[request.pantalla]}
    selection = conversational_ai.select_guides(
        {"guias": [{"id": key, "titulo": entry.guide.titulo, "terminos": terms}
                   for key, (entry, terms) in candidates.items()]}, GuideSelection,
    )
    if selection and selection.guias and set(selection.guias) <= candidates.keys():
        return HelpResponse(mensaje="Encontré esta guía verificada.",
                            guias=[candidates[k][0].guide for k in dict.fromkeys(selection.guias)],
                            fuente="gemini")
    return HelpResponse(mensaje="Consulta esta guía del sistema.",
                        guias=[entry.guide for entry, _ in candidates.values()], fuente="estatica")
