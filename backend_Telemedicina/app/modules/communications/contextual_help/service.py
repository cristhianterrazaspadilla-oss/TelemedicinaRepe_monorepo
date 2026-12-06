import re

from fastapi import HTTPException

from app.core import conversational_ai
from .catalog import AUTHENTICATED, CATALOG, STAFF
from .schemas import Guide, GuideSelection, HelpAction, HelpRequest, HelpResponse

SCREENS = {
    "inicio": AUTHENTICATED, "panel_admin": frozenset({"admin"}),
    **{entry.guide.destino: entry.roles for entry in CATALOG},
}
PRIORITIES = {
    "global": ("panel_global", "clinicas", "solicitudes"),
    "admin": ("reportes", "pacientes_panel", "documentos_panel"),
    "medico": ("agenda", "resultados_laboratorio", "documentos_panel"),
    "recepcion": ("consultas", "agenda", "pacientes_panel"),
    "paciente": ("mis_citas", "mis_documentos", "especialistas"),
}
BOOKING = HelpAction(tipo="reservar", id="reservar_consulta", etiqueta="Reservar consulta")
SENSITIVE = re.compile(
    r"\b(?:mi diagnostico|mis sintomas|mi medicacion|mi historial|informe adjunto|carnet|contrasena|"
    r"telefono|correo electronico|cedula|pasaporte|historia clinica de|me duele|tengo fiebre)\b"
)
IDENTIFIERS = re.compile(r"https?://\S+|www\.\S+|\S+@\S+|[\w-]*\d[\w./-]*", re.IGNORECASE)
BOOKING_REQUEST = re.compile(
    r"^(?:por favor[, ]+|hola[, ]+)?(?:(?:quiero|necesito|me gustaria|quisiera|deseo)\s+"
    r"(?:(?:reservar|agendar|programar|sacar|pedir|solicitar)\s+)?(?:un[ao]?\s+)?(?:cita|consulta|turno)\b"
    r"|(?:reservar|agendar|programar)\s+(?:un[ao]?\s+)?(?:cita|consulta|turno)\b)"
)
FOLLOW_UP = re.compile(r"^(?:y\s+)?(?:como|donde)\s+(?:entro|accedo|llego|lo veo|la veo|lo abro|la abro|hago|sigo)\b")
GREETING = re.compile(r"^(?:hola|buen dia|buenos dias|buenas tardes|buenas noches|buenas)[!.,\s]*$")
DISCOVERY = re.compile(r"^(?:que puedes hacer|en que me puedes ayudar|que opciones hay|ayuda|que funciones hay)[?.,\s]*$")
INTRO_WORDS = frozenset((
    "a abajo aqui asi bien claro con como consulta consultar cual cualquiera cuando de dime donde el en "
    "encuentras esta estas este esto estos funciona funciones guia guias hay hola la las lo los mas "
    "abrir desde mostrar navegar necesitarias opciones para paso pasos por puedes puedo que quieres revisar se "
    "selecciona si siguiente sobre te tienes un una usa ver ves y"
).split())


def _introduction(text: str) -> str:
    plain = conversational_ai.normalized(text)
    if re.fullmatch(r"[a-z ¿?¡!.,]+", plain) and set(re.findall(r"[a-z]+", plain)) <= INTRO_WORDS:
        return text
    return ""


def _suggestion(guide: Guide) -> HelpAction:
    return HelpAction(tipo="orientar", id=guide.id, etiqueta=guide.titulo)


def _discovery(available: dict[str, Guide], role: str, screen: str, can_book: bool, page: int):
    priority = dict.fromkeys((screen, *PRIORITIES[role], *available))
    options = [_suggestion(available[key]) for key in priority if key in available]
    if can_book:
        options.insert(0, BOOKING)
    offset = 3 * page
    actions = options[offset:offset + 3]
    guides = [available[action.id] for action in actions if action.tipo == "orientar"]
    return guides, actions, len(options) > offset + 3


def answer(
    request: HelpRequest, role: str, permissions: set[str], *,
    active_doctor: bool = False, can_book: bool = False, previous_topics: tuple[str, ...] = (),
) -> HelpResponse:
    if request.pantalla not in SCREENS:
        raise HTTPException(422, "Pantalla desconocida")
    entries = [entry for entry in CATALOG if role in entry.roles
               and entry.permissions <= permissions and (not entry.active_doctor or active_doctor)]
    available = {entry.guide.id: entry.guide for entry in entries}
    if role not in SCREENS[request.pantalla] or (
        request.pantalla != "inicio" and request.pantalla != "panel_admin" and request.pantalla not in available
    ):
        raise HTTPException(403, "Pantalla fuera del contexto autorizado")

    can_book = role == "paciente" and can_book
    prior = [available[key] for key in previous_topics if key in available]
    discovery = _discovery(available, role, request.pantalla, can_book, request.pagina)

    def discover(message: str, source="estatica"):
        guides, actions, more = discovery
        return HelpResponse(mensaje=message, intencion="descubrir", guias=guides, acciones=actions,
                            tiene_mas=more, fuente=source, puede_reservar=can_book)

    def clarify(guides: list[Guide], source="estatica", intro=""):
        return HelpResponse(
            mensaje=intro or "¿A cuál de estas funciones te refieres?", intencion="aclarar",
            guias=guides, acciones=[_suggestion(guide) for guide in guides],
            fuente=source, puede_reservar=can_book,
        )

    def orient(guide: Guide, *, opening=False, source="estatica", intro=""):
        action = HelpAction(tipo="abrir", id=guide.destino, etiqueta=f"Abrir {guide.titulo}")
        instruction = f"Usa el botón para abrir {guide.titulo}." if opening else guide.pasos[0]
        return HelpResponse(
            mensaje=f"{intro} {instruction}".strip(),
            intencion="abrir" if opening else "orientar", guias=[guide], acciones=[action],
            fuente=source, puede_reservar=can_book,
        )

    if request.tema:
        if request.tema not in available:
            known = any(entry.guide.id == request.tema for entry in CATALOG)
            raise HTTPException(403 if known else 422, "Tema fuera del contexto autorizado")
        return orient(available[request.tema])
    if not request.mensaje:
        return discover("¿En qué te puedo orientar?" if not request.pagina else "También puedes consultar estas funciones.")

    question = conversational_ai.normalized(request.mensaje).strip(" ¿?¡!")
    if SENSITIVE.search(question) or "\n" in question or len(question) > 240:
        return discover("Describe la función que buscas sin incluir datos personales o clínicos.")
    if request.pantalla == "resultados_laboratorio" and question.rstrip(" .") in {"mediciones", "evolucion"}:
        question = question.rstrip(" .") + " de laboratorio"

    matches = [entry.guide for entry in entries
               if any(conversational_ai.contains_phrase(question, term) for term in entry.terms)]
    follow_up = bool(FOLLOW_UP.match(question))
    if follow_up and not matches:
        matches = prior
    elif len(matches) > 1 and request.pantalla in [guide.id for guide in matches]:
        if sum(guide.destino == "resultados_laboratorio" or guide.id.endswith("_laboratorio")
               for guide in matches) <= 1:
            matches = [available[request.pantalla]]

    if len(matches) > 1:
        return clarify(matches[:3])

    if can_book and BOOKING_REQUEST.match(question):
        return HelpResponse(mensaje="Vamos a buscar una consulta.", intencion="reservar",
                            acciones=[BOOKING], puede_reservar=True)

    selection = conversational_ai.select_guides({
        "consulta": IDENTIFIERS.sub(" ", question).strip(),
        "pantalla": request.pantalla,
        "temas_previos": [guide.id for guide in prior],
        "coincidencias": [guide.id for guide in matches],
        "puede_reservar": can_book,
        "guias": [{"id": entry.guide.id, "titulo": entry.guide.titulo, "terminos": entry.terms}
                  for entry in entries],
    }, GuideSelection)
    if selection and len(set(selection.guias)) == len(selection.guias) and set(selection.guias) <= available.keys():
        guides = [available[key] for key in selection.guias]
        intro = _introduction(selection.introduccion)
        expected = [guide.id for guide in matches]
        if intro and selection.intencion in {"orientar", "abrir"} and len(guides) == 1:
            if not expected or selection.guias == expected:
                return orient(guides[0], opening=follow_up or selection.intencion == "abrir", source="gemini", intro=intro)
        if selection.intencion == "aclarar" and len(guides) > 1 and not expected:
            return clarify(guides, "gemini", intro)
        if intro and selection.intencion == "descubrir" and not guides and not expected:
            return discover(intro, "gemini")
        if selection.intencion == "reservar" and can_book and not guides and not follow_up:
            if not re.search(r"\b(?:no|confirm\w*|mis citas|mi cita|ya tengo)\b", question):
                if not question.startswith(("como ", "donde ", "que ")):
                    return HelpResponse(mensaje="Vamos a buscar una consulta.", intencion="reservar",
                                        acciones=[BOOKING], fuente="gemini", puede_reservar=True)
            return HelpResponse(mensaje="¿Quieres consultar tus citas o buscar una nueva consulta?",
                                intencion="aclarar", acciones=[_suggestion(available["mis_citas"]), BOOKING],
                                fuente="gemini", puede_reservar=True)
        if selection.intencion == "fuera_de_alcance" and not guides and not expected:
            return HelpResponse(mensaje="No encuentro una función verificada para esa consulta. ¿Qué pantalla o tarea necesitas?",
                                intencion="fuera_de_alcance", fuente="gemini", puede_reservar=can_book)

    fallback = "La orientación automática no está disponible."
    if GREETING.fullmatch(question) or DISCOVERY.fullmatch(question):
        return discover(f"{fallback} Puedo mostrarte estas funciones.")
    if matches:
        response = orient(matches[0], opening=follow_up or question.startswith(("abre ", "abrir ")))
        response.mensaje = f"{fallback} {response.mensaje}"
        return response
    return HelpResponse(
        mensaje=f"{fallback} Indica la función o pantalla para buscar una guía verificada.",
        intencion="aclarar", puede_reservar=can_book,
    )
