from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Preferences(Request):
    especialidad: str | None = Field(default=None, min_length=1, max_length=100)
    fecha: date | None = None
    franja: Literal["MANANA", "TARDE", "CUALQUIERA"] | None = None
    modalidad: Literal["PRESENCIAL", "TELECONSULTA", "CUALQUIERA"] | None = None


class TurnMessage(Request):
    revision: int = Field(ge=0)
    mensaje: str = Field(min_length=1, max_length=500)


class Search(Request):
    revision: int = Field(ge=0)
    preferencias: Preferences


class SelectOption(Request):
    revision: int = Field(ge=0)
    opcion_id: UUID


class ConfirmProposal(Request):
    propuesta_id: UUID


class Slot(BaseModel):
    id: UUID
    fecha: date
    hora_inicio: str
    hora_fin: str
    zona: str
    medico: str
    especialidad: str | None
    servicio: str
    modalidad: Literal["PRESENCIAL", "TELECONSULTA"]
    precio: Decimal
    moneda: Literal["BOB"] = "BOB"
    duracion_minutos: int


class Proposal(BaseModel):
    id: UUID
    vence: datetime
    turno: Slot


class Receipt(BaseModel):
    id_cita: int
    estado: Literal["PENDIENTE"]
    destino: Literal["mis_citas"] = "mis_citas"


Interpretation = Literal["validada", "respaldo", "aclaracion"]


class BookingResponse(BaseModel):
    id: UUID
    revision: int
    estado: Literal["RECOPILANDO", "OPCIONES", "PROPUESTA", "REGISTRADA"]
    preferencias: Preferences
    especialidades: list[str]
    opciones: list[Slot]
    propuesta: Proposal | None
    resultado: Receipt | None
    mensaje: str
    fuente: Literal["agenda", "gemini", "estatica"] = "agenda"
    interpretacion: Interpretation | None = None
