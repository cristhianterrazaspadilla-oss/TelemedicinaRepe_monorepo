from datetime import datetime, timedelta

PLAZO_PROVEEDOR = timedelta(seconds=70)


def resultado(segmento, now):
    estado = segmento.get("estado", "LISTO")
    if estado == "PENDIENTE" and now >= datetime.fromisoformat(segmento["fecha"]) + PLAZO_PROVEEDOR:
        return "FALTANTE"
    return estado


def transcurrido_ms(inicio, now):
    return max(0, int((now - inicio).total_seconds() * 1000)) if inicio else 0


def ordenar(segmentos, inicio, now):
    def posicion(segmento):
        inicio_ms = segmento.get("inicio_ms")
        if inicio_ms is None:
            return transcurrido_ms(inicio, datetime.fromisoformat(segmento["fecha"]))
        return inicio_ms

    textos = [dict(s, solapamiento=False) for s in segmentos if resultado(s, now) == "LISTO"]
    textos.sort(key=lambda s: (posicion(s), s["rol"], s.get("secuencia") or 0, s["id"]))
    con_intervalo = [s for s in textos if s.get("inicio_ms") is not None]
    for i, a in enumerate(con_intervalo):
        desde_a = a["inicio_ms"] - a["incertidumbre_ms"]
        hasta_a = a["inicio_ms"] + a["duracion_ms"] + a["incertidumbre_ms"]
        for b in con_intervalo[i + 1:]:
            if a["rol"] == b["rol"]:
                continue
            desde_b = b["inicio_ms"] - b["incertidumbre_ms"]
            hasta_b = b["inicio_ms"] + b["duracion_ms"] + b["incertidumbre_ms"]
            if desde_a < hasta_b and desde_b < hasta_a:
                a["solapamiento"] = b["solapamiento"] = True
    return textos
