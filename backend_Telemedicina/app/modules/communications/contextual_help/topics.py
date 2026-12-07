"""Resolve catalogue subjects before deciding access or executing a read."""
import re

from app.core.conversational_ai import normalized

from .catalog import CATALOG
from .schemas import Guide

CONCEPTUAL = re.compile(
    r"\b(?:que significa|que (?:es|son)(?!\s+lo que)|para que (?:sirven?|se usan?|se utilizan?)|"
    r"(?:como|de que manera) funcionan?|en que consiste|"
    r"de que trata|a que se refiere|que hago aqui|que puedo hacer aqui|como empiezo aqui)\b"
)
NEXT_STEP = re.compile(r"^(?:y\s+)?(?:que (?:hago|sigue|viene) (?:ahora|despues|a continuacion)|ahora que hago|como sigo|cual es el siguiente paso)\b")
FOLLOW_UP = re.compile(
    r"^(?:y\s+)?(?:(?:como|(?:por )?donde)\s+(?:(?:puedo|podria|debo)\s+)?"
    r"(?:entro|entrar|ingreso|ingresar|accedo|acceder|llego|lo veo|la veo|lo abro|la abro|abro|abrir|hago|sigo)"
    r"|(?:(?:ya|ahora)\s+)?(?:puedo|podria|debo|quiero)\s+(?:entrar|ingresar|acceder))\b"
    r"(?:[,]?\s+por favor)?"
)
FAMILIES = {
    "mis_citas": "consultas", "mis_documentos": "documentos_panel", "mi_lista_espera": "lista_espera",
    "mi_fila": "fila_panel", "mi_hce": "hce_panel", "teleconsulta_medico": "consulta_virtual_panel",
    "teleconsulta_paciente": "consulta_virtual_panel", "mis_recetas": "recetas_medico",
    "mis_tratamientos": "tratamientos_medico",
}
GUIDES = {entry.guide.id: entry.guide for entry in CATALOG}
def _topic_text(text: str) -> str:
    return re.sub(r"\b(?:del|de\s+el)\b", "de", normalized(text))


def is_access_reference(question: str) -> bool:
    return FOLLOW_UP.fullmatch(question.rstrip(" .")) is not None


ALIASES = tuple(
    (FAMILIES.get(entry.guide.id, entry.guide.id), re.compile(
        r"(?<!\w)" + re.escape(_topic_text(term)) + r"(?!\w)"
    ))
    for entry in CATALOG for term in (*entry.terms, entry.guide.titulo)
)


def identify_topics(question: str, available: dict[str, Guide]) -> list[Guide]:
    """Overlapping mentions use their most specific name. Variants share a subject."""
    question = _topic_text(question)
    hits = [(match.start(), match.end(), family)
            for family, pattern in ALIASES for match in pattern.finditer(question)]
    families = dict.fromkeys(
        family for start, end, family in sorted(hits)
        if not any(left <= start and end <= right and (start, end) != (left, right)
                   for left, right, _ in hits)
    )
    return [
        next((guide for key, guide in available.items() if FAMILIES.get(key, key) == family), GUIDES[family])
        for family in families
    ]
