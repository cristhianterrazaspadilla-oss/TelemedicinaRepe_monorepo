from dataclasses import dataclass
from datetime import date, timedelta
import re

from app.core.conversational_ai import booking_arguments, contains_phrase, normalized

from .schemas import Interpretation, Preferences

MONTHS = {name: number for number, name in enumerate((
    "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
    "agosto", "septiembre", "octubre", "noviembre", "diciembre",
), start=1)}
WRITTEN_DATE = re.compile(
    r"\b(\d{1,2})\s+de\s+(" + "|".join(MONTHS) + r"|setiembre)(?:\s+de(?:l)?\s+(\d{4}))?\b"
)
ISO_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
NUMERIC_DATE = re.compile(r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b")
BAND_MORNING = r"\b(?:(?:por|en)\s+la|(?:franja|turno)(?:\s+de)?(?:\s+la)?|la)\s+manana\b"
INDEPENDENT_FIELDS = r"especialidad|franja(?: horaria)?|modalidad"
NO_PREFERENCE = re.compile(
    r"\b(?:cualquier(?:a)?(?:\s+de)?|sin preferencias?(?:\s+(?:de|por))?|"
    r"no tengo preferencias?(?:\s+(?:de|por))?)\s+(?:" + INDEPENDENT_FIELDS + r")"
    r"(?:(?:,\s*(?:y\s+)?|\s+y\s+)(?:" + INDEPENDENT_FIELDS + r"))*\b"
)
POSTPOSED = re.compile(
    r"\b(" + INDEPENDENT_FIELDS + r")(?:\s+(?:a|por))?\s+(?:cualquiera|indiferente|sin preferencias?)\b"
)
CHANGE_FIELD = re.compile(
    r"\b(?:(?:cambia(?:r|me)?|modifica(?:r|me)?)\s+(?:(?:de|la|el|mi|una?)\s+){0,2}|otr[ao]\s+)"
    r"(fecha|especialidad|franja|modalidad|horario|hora)\b"
)
FIELD_ORDER = ("especialidad", "fecha", "franja", "modalidad")
CLAUSE = re.compile(r"[,;.!]|\bpero\b")
NEGATION = re.compile(r"\b(?:no|sin|excepto|antes|despues)\b")


@dataclass(frozen=True)
class ParsedMessage:
    preferences: Preferences
    interpretation: Interpretation | None = None
    clarify: tuple[str, ...] = ()


def _dates(text: str, today: date) -> tuple[set[str], bool]:
    recognized: set[str] = set()
    invalid = bool(NUMERIC_DATE.search(text))
    for match in ISO_DATE.findall(text):
        try:
            recognized.add(date.fromisoformat(match).isoformat())
        except ValueError:
            invalid = True
    for day, month, year in WRITTEN_DATE.findall(text):
        try:
            if not year:
                raise ValueError
            recognized.add(date(int(year), MONTHS[month.replace("setiembre", "septiembre")], int(day)).isoformat())
        except ValueError:
            invalid = True
    relative = re.sub(BAND_MORNING, "", text)
    for pattern, offset in ((r"\bpasado manana\b", 2), (r"\bmanana\b", 1), (r"\bhoy\b", 0)):
        if re.search(pattern, relative):
            recognized.add((today + timedelta(days=offset)).isoformat())
            relative = re.sub(pattern, "", relative)
    return recognized, invalid


def _choices(text: str, catalog: dict[str, int], today: date) -> tuple[dict[str, set[str]], bool]:
    dates, invalid_date = _dates(text, today)
    values = {
        "especialidad": {name for name in catalog if contains_phrase(text, name)},
        "fecha": dates,
        "franja": {"MANANA"} if re.search(BAND_MORNING, text) else set(),
        "modalidad": set(),
    }
    for field, value, terms in (
        ("franja", "TARDE", ("tarde",)),
        ("franja", "CUALQUIERA", ("cualquier hora",)),
        ("modalidad", "PRESENCIAL", ("presencial",)),
        ("modalidad", "TELECONSULTA", ("virtual", "teleconsulta", "telemedicina")),
    ):
        if any(contains_phrase(text, term) for term in terms):
            values[field].add(value)
    return values, invalid_date


def parse_message(message: str, catalog: dict[str, int], today: date) -> ParsedMessage:
    text = normalized(message)
    choices: dict[str, set[str]] = {field: set() for field in FIELD_ORDER}
    unresolved: set[str] = set()
    for pattern in (NO_PREFERENCE, POSTPOSED):
        for match in pattern.finditer(text):
            fields = {field for field in ("especialidad", "franja", "modalidad")
                      if contains_phrase(match.group(), field)}
            if NEGATION.search(CLAUSE.split(text[:match.start()])[-1]):
                unresolved.update(fields)
            else:
                for field in fields:
                    choices[field].add("CUALQUIERA")
        text = pattern.sub("", text)

    if re.fullmatch(r"[\s¿¡]*(?:sin preferencias?|no tengo preferencias?)[\s.!?]*", text):
        for field in ("especialidad", "franja", "modalidad"):
            choices[field].add("CUALQUIERA")
        text = ""

    for clause in CLAUSE.split(text):
        found, invalid = _choices(clause, catalog, today)
        if invalid:
            unresolved.add("fecha")
        if NEGATION.search(clause):
            unresolved.update(field for field, values in found.items() if values)
            if not invalid and not any(found.values()):
                unresolved.add("general")
            continue
        for field, values in found.items():
            choices[field].update(values)

    requested_changes = {"franja" if field in {"horario", "hora"} else field for field in CHANGE_FIELD.findall(text)}
    for field, values in choices.items():
        if len(values) > 1 or (field in requested_changes and not values):
            unresolved.add(field)
    stable = {field: next(iter(values)) for field, values in choices.items() if values and field not in unresolved}
    prefs = Preferences.model_validate(stable)
    if unresolved:
        return ParsedMessage(prefs, "aclaracion", tuple(field for field in (*FIELD_ORDER, "general") if field in unresolved))
    if not stable:
        return ParsedMessage(prefs)
    generated = booking_arguments({field: [value] for field, value in stable.items()})
    return ParsedMessage(prefs, "validada" if generated == stable else "respaldo")
