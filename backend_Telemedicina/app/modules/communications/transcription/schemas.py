from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

Role = Literal["DOCTOR", "PACIENTE"]


class Consentimiento(BaseModel):
    model_config = ConfigDict(extra="forbid")
    acepta: bool
    cliente: UUID


class Revision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=1)


class ResumenEditado(Revision):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    texto: str = Field(min_length=1, max_length=8000)


class Captura(BaseModel):
    secuencia: int = Field(ge=1, le=100_000)
    inicio_ms: int = Field(ge=0, le=86_400_000)
    duracion_ms: int = Field(ge=1, le=20_000)
    incertidumbre_ms: int = Field(ge=0, le=4_000)


class Segmento(BaseModel):
    id: UUID
    rol: Role
    fecha: datetime
    texto: str
    secuencia: int | None = None
    inicio_ms: int | None = None
    duracion_ms: int | None = None
    incertidumbre_ms: int | None = None
    solapamiento: bool = False


class EstadoTranscripcion(BaseModel):
    habilitada: bool
    rol: Role
    consentimiento_propio: bool = False
    consentimiento_ajeno: bool = False
    activa: bool = False
    captura_propia: bool = False
    transcurrido_ms: int = 0
    pendientes: int = 0
    faltantes: int = 0
    finalizada: bool = False
    parcial: bool = True
    epoca: int = 0
    revision: int = 0
    segmentos: list[Segmento] = Field(default_factory=list)
    resumen: str | None = None
    confirmado_en: datetime | None = None
    confirmado_por: int | None = None
