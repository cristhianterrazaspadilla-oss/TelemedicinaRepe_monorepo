from app.core.conversational_ai import normalized

PARAMETERS = {
    "GLUCOSA": ("Glucosa", ("glucosa", "glucemia", "glicemia"), ("mg/dL", "mmol/L")),
    "HEMOGLOBINA": ("Hemoglobina", ("hemoglobina", "hb", "hgb"), ("g/dL", "g/L")),
    "CREATININA": ("Creatinina", ("creatinina", "creatinina serica"), ("mg/dL", "µmol/L")),
    "LEUCOCITOS": ("Leucocitos", ("leucocitos", "wbc"), ("10^3/µL", "10^9/L")),
    "PLAQUETAS": ("Plaquetas", ("plaquetas", "plt"), ("10^3/µL", "10^9/L")),
    "NITRITOS": ("Nitritos", ("nitritos",), ()),
}


def identify_parameter(name: str) -> str | None:
    return next((code for code, (_, aliases, _) in PARAMETERS.items() if normalized(name.strip()) in aliases), None)


def normalize_unit(parameter: str | None, unit: str | None) -> str | None:
    if parameter is None or not unit:
        return None
    canonical = unit.casefold().replace(" ", "").replace("μ", "µ")
    return next((candidate for candidate in PARAMETERS[parameter][2] if candidate.casefold() == canonical), None)
