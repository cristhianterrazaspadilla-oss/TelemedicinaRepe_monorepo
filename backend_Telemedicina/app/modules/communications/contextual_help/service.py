import logging
import re

from fastapi import HTTPException

from app.core import conversational_ai
from .catalog import AUTHENTICATED, CATALOG, PURPOSES
from .queries import CLARIFICATION_PROMPTS, WRITE_OR_FOREIGN, QueryActor, allows_query, execute, listing_action, query_fragment, query_hint
from .schemas import Guide, GuideSelection, HelpAction, HelpRequest, HelpResponse, Operation, QueryContext, QuerySelection, QuickAccess
from . import video
from .topics import CONCEPTUAL, FOLLOW_UP, NEXT_STEP, identify_topics, is_access_reference

logger = logging.getLogger(__name__)

SCREENS = {
    "inicio": AUTHENTICATED, "panel_admin": frozenset({"admin"}),
    **{entry.guide.id: entry.roles for entry in CATALOG},
}
PRIORITIES = {
    "global": ("panel_global", "clinicas", "solicitudes"),
    "admin": ("reportes", "pacientes_panel", "documentos_panel"),
    "medico": ("agenda", "resultados_laboratorio", "documentos_panel"),
    "recepcion": ("consultas", "agenda", "pacientes_panel"),
    "paciente": ("mis_citas", "mis_documentos", "especialistas"),
}
GUIDE_EXAMPLES = {
    "global": "¿Cómo reviso las solicitudes de ingreso?",
    "admin": "¿Cómo genero un reporte?",
    "medico": "¿Cómo uso la agenda?",
    "recepcion": "¿Para qué sirve la fila virtual?",
    "paciente": "¿Cómo busco especialistas?",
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
CURRENT_SCREEN = re.compile(r"\b(?:esta pantalla|esta seccion|este apartado|que hago aqui|que puedo hacer aqui|como empiezo aqui|para que sirve aqui|soy nuevo.*aqui)\b")
COMPARISON = re.compile(r"\b(?:diferencia(?:s)?|distingue|compara|comparar)\b")
OPEN_QUERY_LIST = re.compile(
    r"^(?:por favor[,]?\s+)?(?:(?:quiero|puedo|puedes|podrias|me puedes|me podrias)\s+)?"
    r"(?:(?:ver|abrir|abre|muestra(?:me)?|ensena(?:me)?|consultar|consulta|mostrar|busca)\s+(?:el |la )?"
    r"|(?:llevame|vamos|ir)\s+(?:al |a la ))"
    r"(?:listado(?: completo| original)?|lista(?: completa| original)?)"
    r"(?: de (?:esta|la) consulta)?(?:[,]?\s+por favor)?[.!? ]*$"
)
GREETING_PREFIX = re.compile(
    r"^(?:(?:hola(?: asistente)?|buen dia|buenos dias|buenas tardes|buenas noches|buenas|que tal|como estas)"
    r"(?=$|[\s,.;:!?¡¿])[\s,.;:!?¡¿]*)+"
)
DISCOVERY = re.compile(r"^(?:que puedes hacer|en que me puedes ayudar|que opciones hay|ayuda|que funciones hay)[?.,\s]*$")
_INTRO_CHARACTERS = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ .,!¡?¿;]+")
_INTRO_SENTENCE = re.compile(
    r"(?:(?:hola|buen dia|buenos dias|buenas tardes|buenas noches|buenas|claro|por supuesto|"
    r"con gusto|muy bien|perfecto)(?: )?)?"
    r"(?:"
    r"(?:puedo|podemos) (?:ayudarte|orientarte|guiarte)(?: (?:hoy|sobre (?:estas|las) funciones"
    r"(?: disponibles)?|a (?:encontrar|elegir) (?:la|una) (?:funcion|opcion)))?"
    r"|(?:te (?:puedo|puede) (?:ayudar|orientar)|te (?:ayudo|oriento|guio))(?: hoy)?"
    r"|(?:puedo (?:mostrar|mostrarte)|te (?:muestro|mostrare)) (?:estas|las|algunas) "
    r"(?:funciones|opciones|guias)(?: disponibles)?"
    r"|aqui (?:tienes|estan|van) (?:esta|una|la|estas|las|los) (?:guia|guias|opciones|funciones|pasos)"
    r"|en que (?:(?:te puedo|puedo) (?:ayudar|orientar)|puedo (?:ayudarte|orientarte))(?: hoy)?"
    r"|(?:cual|que (?:funcion|opcion|guia)) (?:quieres|te gustaria|necesitas) (?:ver|consultar|revisar)"
    r"|que te gustaria (?:hacer|consultar)"
    r")?"
)

_INTENT_GUIDE_COUNTS = {
    "descubrir": {0}, "orientar": {1}, "abrir": {1},
    "aclarar": {2, 3}, "reservar": {0}, "fuera_de_alcance": {0}, "consultar": {0},
}


def _introduction(text: object, replacement: str) -> str:
    # Admit conversational sentences whose grammar cannot add instructions or facts.
    if isinstance(text, str) and 0 < len(text) <= 130 and _INTRO_CHARACTERS.fullmatch(text):
        segments = [part.strip() for part in re.split(r"[.,!¡?¿;]+", conversational_ai.normalized(text))
                    if part.strip()]
        if 1 <= len(segments) <= 3 and all(_INTRO_SENTENCE.fullmatch(part) for part in segments):
            return text.strip()
    logger.warning("CU37 Gemini motivo=introduccion_rechazada")
    return replacement


def _selection_rejection(
    selection: GuideSelection, available: dict[str, Guide], expected: list[str], *,
    can_book: bool, follow_up: bool,
    read_operations: set[Operation], accepts_query: bool,
) -> str | None:
    ids = set(selection.guias)
    if len(ids) != len(selection.guias) or ids - available.keys():
        return "ids_rechazados"

    intent = selection.intencion
    if intent == "consultar":
        if not accepts_query or not selection.consulta or ids:
            return "intencion_rechazada"
        return None if selection.consulta.operacion in read_operations else "consulta_rechazada"
    if selection.consulta is not None:
        return "intencion_rechazada"
    if len(ids) not in _INTENT_GUIDE_COUNTS[intent]:
        return "intencion_rechazada"
    if expected and intent in {"descubrir", "aclarar", "fuera_de_alcance"}:
        return "intencion_rechazada"
    if intent == "aclarar" and not ids <= set(expected):
        return "ids_rechazados"
    if intent == "reservar" and (not can_book or follow_up):
        return "intencion_rechazada"
    if intent in {"orientar", "abrir"} and selection.guias != expected:
        return "ids_rechazados"
    return None


def _suggestion(guide: Guide) -> HelpAction:
    return HelpAction(tipo="orientar", id=guide.id, etiqueta=guide.titulo)


def _guide_action(guide: Guide) -> HelpAction:
    labels = {
        "inicio": "Volver a la portada",
        "resultados_laboratorio": "Abrir resultados de laboratorio",
        "alta_laboratorio": "Abrir formulario de laboratorio",
        "especialistas": "Abrir búsqueda de especialistas",
        "solicitar_ficha": "Abrir formulario de ficha",
        "baja": "Abrir solicitud de baja",
    }
    return HelpAction(tipo="abrir", id=guide.destino, etiqueta=labels.get(guide.destino, f"Abrir {guide.titulo}"))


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
    previous_query: QueryContext | None = None, query_actor: QueryActor | None = None,
) -> HelpResponse:
    if request.pantalla not in SCREENS:
        raise HTTPException(422, "Pantalla desconocida")
    entries = [entry for entry in CATALOG if role in entry.roles
               and entry.permissions <= permissions and (not entry.active_doctor or active_doctor)]
    operations = query_actor.allowed() if query_actor else {}
    query_destinations = set(operations.values())
    available = {
        entry.guide.id: entry.guide.model_copy(update={"consulta_disponible": True})
        if entry.guide.destino in query_destinations else entry.guide
        for entry in entries
    }
    if role == "admin":
        available["agenda"] = available["agenda"].model_copy(update={
            "proposito": "En administración, Agenda muestra solicitudes de bloqueo y su estado.",
            "pasos": ["Abre Agenda desde el panel.", "Revisa las solicitudes pendientes para aprobarlas o rechazarlas."],
            "diferencia": "Consultas muestra las citas registradas.",
        })
    if role not in SCREENS[request.pantalla] or (
        request.pantalla != "inicio" and request.pantalla != "panel_admin" and request.pantalla not in available
    ):
        raise HTTPException(403, "Pantalla fuera del contexto autorizado")

    can_book = role == "paciente" and can_book
    prior = [available[key] for key in previous_topics if key in available]

    def discover(source="estatica"):
        page = request.pagina or 0
        guides, actions, more = _discovery(available, role, request.pantalla, can_book, page)
        message = "También puedo orientarte sobre estas funciones."
        if page == 0:
            message = "Puedo explicarte cómo usar las funciones de tu panel."
            if guides:
                message = f"Puedo explicarte cómo usar las funciones de tu panel, como {guides[0].titulo}."
            labels = {
                "citas": "tus citas" if role in {"medico", "paciente"} else "las citas de tu clínica",
                "agenda": "tu agenda por fecha",
                "documentos": "los documentos disponibles para tu sesión",
                "espera": "la lista de espera",
                "videoconsultas": "tus videoconsultas",
            }
            reads = [labels[key] for key in operations]
            if reads:
                description = " y ".join((", ".join(reads[:-1]), reads[-1])) if len(reads) > 1 else reads[0]
                message += f" Puedo consultar {description}."
            if can_book:
                message += " También puedo ayudarte a preparar una reserva."
            examples = [GUIDE_EXAMPLES[role]]
            if "citas" in operations:
                examples.append("¿Qué citas tengo mañana?" if role in {"medico", "paciente"}
                                else "¿Qué citas tiene la clínica hoy?")
            elif "documentos" in operations:
                examples.append("¿Qué documentos tengo disponibles?")
            elif guides:
                examples.append(f"¿Para qué sirve {guides[0].titulo}?")
            message += " Prueba con " + " o ".join(f"«{example}»" for example in examples) + "."
        return HelpResponse(mensaje=message, intencion="descubrir", guias=guides, acciones=actions,
                            tiene_mas=more, fuente=source, puede_reservar=can_book)

    def clarify(guides: list[Guide], source="estatica", intro=""):
        return HelpResponse(
            mensaje=intro or "¿A cuál de estas funciones te refieres?", intencion="aclarar",
            guias=guides, acciones=[_suggestion(guide) for guide in guides],
            fuente=source, puede_reservar=can_book,
        )

    def orient(guide: Guide, *, opening=False, source="estatica", intro=""):
        action = _guide_action(guide)
        if opening:
            instruction = (guide.pasos[0] if guide.destino == "inicio" else
                           f"Pulsa «{action.etiqueta}».")
        elif request.pantalla == guide.id:
            step = guide.pasos[1] if len(guide.pasos) > 1 else guide.pasos[0]
            instruction = f"{guide.proposito} {step}"
        else:
            instruction = f"{guide.proposito} {guide.pasos[0]}"
        return HelpResponse(
            mensaje=f"{intro} {instruction}".strip(),
            intencion="abrir" if opening else "orientar", guias=[guide], acciones=[action],
            fuente=source, puede_reservar=can_book,
        )

    def explain(guide: Guide, *, next_step=False):
        position = int(request.pantalla == guide.id) + int(next_step)
        step = guide.pasos[min(position, len(guide.pasos) - 1)]
        if next_step:
            message = f"Para continuar en {guide.titulo}, sigue este paso: {step}"
        else:
            message = " ".join(part for part in (guide.proposito, guide.diferencia, step) if part)
        result = HelpResponse(mensaje=message, intencion="orientar", guias=[guide],
                              acciones=[_guide_action(guide)], puede_reservar=can_book)
        if previous_query and operations.get(previous_query.operacion) == guide.id:
            result._query = previous_query
        return result

    def restricted(guides: list[Guide]) -> HelpResponse:
        return HelpResponse(
            mensaje=f"«{guides[0].titulo}» no está disponible para tu rol o tus permisos en esta sesión.",
            intencion="fuera_de_alcance", puede_reservar=can_book,
        )

    if request.tema:
        if request.tema not in available:
            known = any(entry.guide.id == request.tema for entry in CATALOG)
            raise HTTPException(403 if known else 422, "Tema fuera del contexto autorizado")
        return orient(available[request.tema])
    if request.pagina is not None:
        return discover()
    if not request.mensaje:
        _, actions, more = _discovery(available, role, request.pantalla, can_book, 0)
        shortcuts = QuickAccess(acciones=[action for action in actions if action.tipo == "orientar"], tiene_mas=more)
        return HelpResponse(mensaje="¿En qué te puedo ayudar?", intencion="bienvenida",
                            accesos_rapidos=shortcuts, puede_reservar=can_book)

    question = conversational_ai.normalized(request.mensaje).strip(" ¿?¡!")
    if SENSITIVE.search(question) or "\n" in question or len(question) > 240:
        return HelpResponse(mensaje="Describe la función que buscas sin incluir datos personales o clínicos.",
                            intencion="aclarar", puede_reservar=can_book)
    greeting = GREETING_PREFIX.match(question)
    if greeting:
        question = question[greeting.end():]
        if not question:
            return HelpResponse(mensaje="¡Hola! ¿En qué puedo ayudarte hoy?", intencion="saludar", puede_reservar=can_book)
    if DISCOVERY.fullmatch(question):
        return discover()
    if request.pantalla == "resultados_laboratorio" and question.rstrip(" .") in {"mediciones", "evolucion"}:
        question = question.rstrip(" .") + " de laboratorio"

    subjects = identify_topics(question, available)
    matches = [guide for guide in subjects if guide.id in available]
    denied = [guide for guide in subjects if guide.id not in available]
    follow_up = bool(FOLLOW_UP.match(question))
    access_reference = not subjects and is_access_reference(question)
    video_destination = operations.get("videoconsultas")
    video_hint = (
        video.hint(question, previous_query if not subjects else None)
        if video_destination and not WRITE_OR_FOREIGN.search(question)
        and all(guide.id == video_destination for guide in subjects) else None
    )

    if COMPARISON.search(question):
        if len(subjects) == 2:
            explanation = " ".join(guide.proposito for guide in subjects)
            if denied:
                explanation += " " + restricted(denied).mensaje
                if len(denied) == 2:
                    explanation += f" «{denied[1].titulo}» tampoco está disponible en esta sesión."
            return HelpResponse(mensaje=explanation, intencion="orientar", guias=matches,
                                acciones=[_guide_action(guide) for guide in matches], puede_reservar=can_book)
        return clarify(matches[:3], intro="¿Qué dos apartados quieres comparar?")

    if denied and not matches and not video_hint:
        return restricted(denied)
    if denied and not video_hint:
        options = ", ".join(guide.titulo for guide in matches)
        return clarify(matches[:3], intro=f"{restricted(denied).mensaje} ¿Quieres ayuda sobre {options}?")

    next_step = bool(NEXT_STEP.match(question))
    if CURRENT_SCREEN.search(question) or CONCEPTUAL.search(question) or next_step:
        current = available.get(request.pantalla)
        targets = matches or ([current] if CURRENT_SCREEN.search(question) and current else prior)
        if not targets and current:
            targets = [current]
        if len(targets) == 1:
            return explain(targets[0], next_step=next_step)
        if CURRENT_SCREEN.search(question) and not targets:
            return HelpResponse(
                mensaje=f'{PURPOSES["inicio"]} Empieza por uno de los accesos de la portada o pulsa Ayuda.',
                intencion="orientar", puede_reservar=can_book,
            )
        return clarify(targets[:3], intro="¿De qué apartado quieres que te explique el funcionamiento?"
                       if not targets else "")

    asks_for_list = bool(OPEN_QUERY_LIST.fullmatch(question))
    if (asks_for_list or access_reference) and not video_hint:
        if query_actor and previous_query and previous_query.operacion in operations:
            if previous_query.por_aclarar:
                result = HelpResponse(mensaje=CLARIFICATION_PROMPTS[previous_query.por_aclarar[0]],
                                      intencion="aclarar", puede_reservar=can_book)
            else:
                if previous_query.operacion == "videoconsultas":
                    reply, reply._query = execute(question, QuerySelection(operacion="videoconsultas"),
                                                 query_actor, previous_query)
                    reply.puede_reservar = can_book
                    return reply
                action = listing_action(previous_query, query_actor)
                result = HelpResponse(mensaje="Puedes abrir el listado con los filtros de tu consulta.",
                                      intencion="abrir", acciones=[action], puede_reservar=can_book)
            result._query = previous_query
            return result
        if asks_for_list:
            example = next((available[key].titulo for key in PRIORITIES[role] if key in available), None)
            prompt = "¿Qué listado quieres abrir?"
            if example:
                prompt += f" Indica el apartado, por ejemplo «{example}»."
            return HelpResponse(mensaje=prompt, intencion="aclarar", puede_reservar=can_book)
        if not prior:
            return clarify([], intro="¿A qué función o pantalla quieres entrar?")
        matches = prior
    elif len(matches) > 1 and request.pantalla in [guide.id for guide in matches]:
        if sum(guide.destino == "resultados_laboratorio" or guide.id.endswith("_laboratorio")
               for guide in matches) <= 1:
            matches = [available[request.pantalla]]

    hint = video_hint or (query_hint(question, previous_query) if query_actor else None)

    if len(matches) > 1 and not hint:
        return clarify(matches[:3])

    if can_book and BOOKING_REQUEST.match(question):
        return HelpResponse(mensaje="Vamos a buscar una consulta.", intencion="reservar",
                            acciones=[BOOKING], puede_reservar=True)

    read_operations = set(operations)
    if not video_hint and not video.SUBJECT.search(question):
        read_operations.discard("videoconsultas")
    selection = conversational_ai.select_guides({
        "consulta": IDENTIFIERS.sub(" ", question).strip(),
        "pantalla": request.pantalla,
        "temas_previos": [guide.id for guide in prior],
        "coincidencias": [guide.id for guide in matches],
        "puede_reservar": can_book,
        "operaciones": [operation for operation in operations if operation in read_operations],
        "operacion_previa": previous_query.operacion if previous_query else None,
        "filtros_por_aclarar": previous_query.por_aclarar if previous_query else [],
        "guias": [{"id": entry.guide.id, "titulo": entry.guide.titulo, "terminos": entry.terms}
                  for entry in entries],
    }, GuideSelection)
    rejected = None
    candidate = None
    if isinstance(selection, GuideSelection):
        accepts_query = bool(read_operations and (video_hint or (not access_reference and allows_query(question)))
                             and (previous_query or not query_fragment(question)))
        rejected = _selection_rejection(
            selection, available, [guide.id for guide in matches],
            can_book=can_book, follow_up=follow_up,
            read_operations=read_operations, accepts_query=accepts_query,
        )
        if not rejected and selection.intencion == "consultar":
            candidate = selection.consulta
            if (hint and (candidate.operacion != hint.operacion or candidate.seguimiento not in {None, hint.seguimiento})
                or not hint and (candidate.seguimiento or matches and
                                 operations.get(candidate.operacion) not in {guide.id for guide in matches})):
                rejected, candidate = "consulta_rechazada", None
        if rejected:
            logger.warning("CU37 Gemini motivo=%s", rejected)

    if query_actor and (candidate or hint):
        query = candidate or hint
        if candidate and hint:
            query = candidate.model_copy(update={
                "seguimiento": hint.seguimiento,
                "periodo": hint.periodo if hint.operacion == "videoconsultas" else candidate.periodo,
            })
        reply, reply._query = execute(question, query, query_actor, previous_query)
        reply.fuente = "gemini" if candidate else "estatica"
        reply.puede_reservar = can_book
        if selection is None and not video_hint:
            reply.mensaje = "La orientación automática no está disponible. " + reply.mensaje
        return reply

    if isinstance(selection, GuideSelection) and not rejected:
        intent = selection.intencion
        if intent in {"orientar", "abrir"}:
            intro = _introduction(selection.introduccion, "Aquí tienes una guía.")
            return orient(available[selection.guias[0]], opening=follow_up or intent == "abrir",
                          source="gemini", intro=intro)
        if intent == "aclarar":
            intro = _introduction(selection.introduccion, "¿A cuál de estas funciones te refieres?")
            return clarify([available[key] for key in selection.guias], "gemini", intro)
        if intent == "descubrir":
            return discover("gemini")
        if intent == "reservar":
            if not re.search(r"\b(?:no|confirm\w*|mis citas|mi cita|ya tengo)\b", question):
                if not question.startswith(("como ", "donde ", "que ")):
                    return HelpResponse(mensaje="Vamos a buscar una consulta.", intencion="reservar",
                                        acciones=[BOOKING], fuente="gemini", puede_reservar=True)
            return HelpResponse(mensaje="¿Quieres consultar tus citas o buscar una nueva consulta?",
                                intencion="aclarar", acciones=[_suggestion(available["mis_citas"]), BOOKING],
                                fuente="gemini", puede_reservar=True)
        return HelpResponse(mensaje="No encuentro una función verificada para esa consulta. ¿Qué pantalla o tarea necesitas?",
                            intencion="fuera_de_alcance", fuente="gemini", puede_reservar=can_book)

    fallback = (
        "La orientación automática no está disponible." if selection is None
        else "Puedo ayudarte con la información verificada del sistema."
    )
    if matches:
        response = orient(matches[0], opening=follow_up or question.startswith(("abre ", "abrir ")))
        response.mensaje = f"{fallback} {response.mensaje}"
        return response
    return HelpResponse(
        mensaje=f"{fallback} Indica la función o pantalla para buscar una guía verificada.",
        intencion="aclarar", puede_reservar=can_book,
    )
