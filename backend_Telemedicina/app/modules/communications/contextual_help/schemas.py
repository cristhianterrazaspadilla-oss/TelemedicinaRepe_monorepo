from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class HelpRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    pantalla: str = Field(min_length=1, max_length=45)
    mensaje: str = Field(default="", max_length=500)


class Guide(BaseModel):
    id: str
    funcion: str
    titulo: str
    requisitos: list[str]
    pasos: list[str]
    errores: list[str]
    destino: str
    version: str = "1.0.0"


class HelpResponse(BaseModel):
    mensaje: str
    guias: list[Guide]
    fuente: Literal["estatica", "gemini"]


class GuideSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    guias: list[str] = Field(max_length=3)
