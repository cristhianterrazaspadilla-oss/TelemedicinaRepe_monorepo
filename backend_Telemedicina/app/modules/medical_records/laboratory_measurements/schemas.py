from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

Number = Annotated[Decimal, Field(max_digits=18, decimal_places=8, allow_inf_nan=False)]
Text = Annotated[str, Field(min_length=1, max_length=200)]
Parameter = Literal["GLUCOSA", "HEMOGLOBINA", "CREATININA", "LEUCOCITOS", "PLAQUETAS", "NITRITOS"]


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class RawRow(Request):
    nombre_original: Text
    tipo: Literal["NUMERICO", "CUALITATIVO", "INTERVALO"]
    valor_original: Text | None = None
    valor_numerico: Number | None = None
    operador: Literal["<", ">", "≤", "≥"] | None = None
    intervalo_min: Number | None = None
    intervalo_max: Number | None = None
    unidad_original: Text | None = None
    referencia_original: Text | None = None
    referencia_min: Number | None = None
    referencia_max: Number | None = None
    fecha_examen: date | None = None
    muestra: Text | None = None
    metodo: Text | None = None
    pagina: int | None = Field(default=None, ge=1, le=5)
    fragmento: str | None = Field(default=None, max_length=500)


class Extraction(Request):
    legible: bool
    nombre_paciente: Text | None = None
    documento_paciente: Text | None = None
    filas: list[RawRow] = Field(max_length=100)


class Row(RawRow):
    id: UUID
    parametro: Parameter | None = None
    revisada: bool = False


class Measurement(Row):
    unidad_normalizada: str | None = None


class Version(BaseModel):
    medicion_id: UUID
    id_resultado: int
    version: int
    vigente: bool
    autor: int
    registrado_en: datetime
    motivo: str | None
    fila: Measurement


class Job(BaseModel):
    estado: Literal["PROCESANDO", "BORRADOR", "FALLIDO", "CONFIRMADO"]
    revision: int
    intentos: int
    identidad: Literal["COINCIDE", "DISCREPA", "INDETERMINADA", "VERIFICADA"]
    error: str | None
    filas: list[Measurement]
    mediciones: list[Version]
    puede_revisar: bool


class Start(Request):
    reintentar: bool = False


class Revision(Request):
    revision: int = Field(ge=0)


class Draft(Revision):
    filas: list[Row] = Field(max_length=100)


class Identity(Revision):
    motivo: str = Field(min_length=10, max_length=500)


class Confirm(Revision):
    operacion: UUID


class Correction(Request):
    version: int = Field(ge=1)
    operacion: UUID
    motivo: str = Field(min_length=10, max_length=500)
    fila: Row
