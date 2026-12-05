from datetime import date
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel

from app.modules.medical_records.laboratory_measurements.schemas import Version


class Entry(Version):
    fecha: date
    fecha_de_resultado: bool


class Point(BaseModel):
    medicion_id: UUID
    fecha: date
    valor: Decimal


class Series(BaseModel):
    parametro: str
    unidad: str
    muestra: str | None
    metodo: str | None
    comparable: bool
    puntos: list[Point]
    diferencia: Decimal | None = None


class Evolution(BaseModel):
    parametros: dict[str, str]
    mediciones: list[Entry]
    series: list[Series]
    avisos: list[str]
