from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


HelpIntent = Literal["descubrir", "orientar", "abrir", "aclarar", "reservar", "fuera_de_alcance"]
ActionType = Literal["orientar", "abrir", "reservar"]


class HelpRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    pantalla: str = Field(min_length=1, max_length=45)
    mensaje: str = Field(default="", max_length=500)
    tema: str | None = Field(default=None, min_length=1, max_length=45)
    pagina: int = Field(default=0, ge=0, le=20)
    contexto: str | None = Field(default=None, max_length=1500)

    @model_validator(mode="after")
    def one_selector(self) -> Self:
        if (self.tema and self.mensaje) or (self.pagina and (self.tema or self.mensaje)):
            raise ValueError("Envía un mensaje, un tema o una página")
        return self


class Guide(BaseModel):
    id: str
    funcion: str
    titulo: str
    requisitos: list[str]
    pasos: list[str]
    errores: list[str]
    destino: str
    version: str = "1.0.0"


class HelpAction(BaseModel):
    tipo: ActionType
    id: str
    etiqueta: str


class HelpResponse(BaseModel):
    mensaje: str
    guias: list[Guide] = Field(default_factory=list)
    fuente: Literal["estatica", "gemini"] = "estatica"
    intencion: HelpIntent = "orientar"
    acciones: list[HelpAction] = Field(default_factory=list)
    tiene_mas: bool = False
    puede_reservar: bool = False
    contexto: str | None = None


class GuideSelection(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    intencion: HelpIntent
    guias: list[str] = Field(max_length=3)
    introduccion: object = Field(default_factory=lambda: None, json_schema_extra={"type": "string", "maxLength": 130})
