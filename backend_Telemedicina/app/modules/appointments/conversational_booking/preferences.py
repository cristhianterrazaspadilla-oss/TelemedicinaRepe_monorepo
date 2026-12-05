import re
from datetime import date, timedelta

from app.core.conversational_ai import booking_arguments, contains_phrase, normalized

from .schemas import Preferences


def parse_message(
    message: str, catalog: dict[str, int], today: date,
) -> tuple[Preferences, str, bool]:
    text = normalized(message)
    choices = {}
    specialties = [name for name in catalog if contains_phrase(text, name)]
    if contains_phrase(text, "cualquier especialidad"):
        specialties.append("CUALQUIERA")
    if specialties:
        choices["especialidad"] = specialties

    dates = set()
    for match in re.findall(r"\b\d{4}-\d{2}-\d{2}\b", text):
        try:
            dates.add(date.fromisoformat(match).isoformat())
        except ValueError:
            return Preferences(), "estatica", True
    relative_text = re.sub(r"\b(?:la|por la|en la) manana\b", "", text)
    for phrase, days in (("pasado manana", 2), ("manana", 1), ("hoy", 0)):
        if contains_phrase(relative_text, phrase):
            dates.add((today + timedelta(days=days)).isoformat())
            relative_text = relative_text.replace(phrase, "")
    if dates:
        choices["fecha"] = sorted(dates)

    for field, terms in (
        ("franja", {"MANANA": ("por la manana", "en la manana", "franja manana"),
                    "TARDE": ("tarde",), "CUALQUIERA": ("cualquier franja", "cualquier hora")}),
        ("modalidad", {"PRESENCIAL": ("presencial",), "TELECONSULTA": ("virtual", "teleconsulta", "telemedicina"),
                       "CUALQUIERA": ("cualquier modalidad",)}),
    ):
        values = [value for value, phrases in terms.items() if any(contains_phrase(text, p) for p in phrases)]
        if values:
            choices[field] = values

    # Las alternativas múltiples y las negaciones requieren una selección explícita.
    ambiguous = re.search(r"\b(no|sin|excepto|antes|despues)\b|\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b", text)
    wants_change = any(contains_phrase(text, phrase) for phrase in (
        "cambiar", "cambia", "modificar", "otra fecha", "otro horario", "otra especialidad",
        "otra modalidad", "otra franja",
    ))
    if ambiguous or (wants_change and not choices) or any(len(values) > 1 for values in choices.values()):
        return Preferences(), "estatica", True
    if not choices:
        return Preferences(), "estatica", False
    recognized = {field: values[0] for field, values in choices.items()}
    generated = booking_arguments(choices)
    if generated == recognized:
        return Preferences.model_validate(generated), "gemini", False
    return Preferences.model_validate(recognized), "estatica", False
