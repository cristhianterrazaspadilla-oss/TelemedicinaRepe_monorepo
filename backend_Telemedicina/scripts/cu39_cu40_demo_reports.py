"""Genera informes impresos ficticios para la demostración CU39–CU40."""
import argparse
from datetime import date
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

PATIENT = "Lucia Laboratorio Demo"
IDENTITY = "390040"


def report_lines(day: date, glucose: int, *, patient: str = PATIENT,
                 identity: str = IDENTITY, expanded: bool = True) -> list[str]:
    lines = [
        f"Paciente: {patient}",
        f"CI: {identity}",
        f"Fecha de examen: {day.isoformat()}",
        "",
        "Prueba de laboratorio         Resultado        Unidad       Referencia",
        f"Glucosa                       {glucose}               mg/dL        70 - 99",
    ]
    if not expanded:
        return [*lines, "", "Glucosa: muestra suero, método enzimático."]
    return [
        *lines,
        "Creatinina                    <5                mg/dL        0.60 - 1.20",
        "Nitritos                      Negativo                       Negativo",
        "Hemoglobina                   13                unidad X     No indicada",
        "",
        "Glucosa y creatinina: muestra suero, método enzimático.",
        "Nitritos: muestra orina, método tira reactiva.",
        "Hemoglobina: muestra sangre, método fotometría.",
    ]


def report_pdf(day: date, glucose: int, *, patient: str = PATIENT,
               identity: str = IDENTITY, expanded: bool = True) -> bytes:
    buffer = BytesIO()
    canvas = Canvas(buffer, pagesize=A4, invariant=True)
    canvas.setTitle("Informe ficticio CU39–CU40")
    canvas.setFillColor(HexColor("#184663"))
    canvas.setFont("Helvetica-Bold", 18)
    canvas.drawString(48, 778, "Laboratorio de demostración")
    canvas.setFont("Helvetica-Bold", 10)
    canvas.drawString(48, 755, "DATOS FICTICIOS PARA PRUEBAS DE SOFTWARE")
    canvas.line(48, 743, 547, 743)
    canvas.setFillColor(HexColor("#1f2937"))
    canvas.setFont("Courier", 10)
    for index, line in enumerate(report_lines(day, glucose, patient=patient, identity=identity, expanded=expanded)):
        canvas.drawString(48, 714 - index * 20, line)
    canvas.save()
    return buffer.getvalue()


def report_image(day: date, glucose: int, kind: str) -> bytes:
    image = Image.new("RGB", (1300, 740), "white")
    draw = ImageDraw.Draw(image)
    draw.text((55, 48), "LABORATORIO DE DEMOSTRACION - DATOS FICTICIOS",
              fill="#184663", font=ImageFont.load_default(size=29))
    for index, line in enumerate(report_lines(day, glucose)):
        draw.text((55, 110 + index * 38), line, fill="#1f2937", font=ImageFont.load_default(size=24))
    buffer = BytesIO()
    image.save(buffer, format=kind)
    return buffer.getvalue()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destino", type=Path)
    destination = parser.parse_args().destino
    destination.mkdir(parents=True, exist_ok=True)
    for day, glucose in ((date(2026, 10, 12), 87), (date(2026, 11, 16), 93)):
        (destination / f"cu39-ficticio-{day}.pdf").write_bytes(report_pdf(day, glucose))
    for extension, kind in (("jpg", "JPEG"), ("png", "PNG")):
        (destination / f"cu39-ficticio-formato.{extension}").write_bytes(report_image(date(2026, 11, 16), 93, kind))


if __name__ == "__main__":
    main()
