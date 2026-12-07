from datetime import date
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, model_validator


GuideIntent = Literal["descubrir", "orientar", "abrir", "aclarar", "reservar", "fuera_de_alcance", "consultar"]
HelpIntent = GuideIntent | Literal["bienvenida", "saludar"]
ActionType = Literal["orientar", "abrir", "reservar"]


class HelpRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    pantalla: str = Field(min_length=1, max_length=45)
    mensaje: str = Field(default="", max_length=500)
    tema: str | None = Field(default=None, min_length=1, max_length=45)
    pagina: int | None = Field(default=None, ge=0, le=20)
    contexto: str | None = Field(default=None, max_length=1500)

    @model_validator(mode="after")
    def one_selector(self) -> Self:
        if (self.tema and self.mensaje) or (self.pagina is not None and (self.tema or self.mensaje)):
            raise ValueError("Envía un mensaje, un tema o una página")
        return self


class Guide(BaseModel):
    id: str
    funcion: str
    titulo: str
    proposito: str = ""
    diferencia: str = ""
    consulta_disponible: bool = False
    requisitos: list[str]
    pasos: list[str]
    errores: list[str]
    destino: str
    version: str = "1.0.0"


class QueryFilters(BaseModel):
    fecha: date | None = None
    desde: date | None = None
    estado: Literal["PENDIENTE", "CONFIRMADA", "COMPLETADA", "CANCELADA"] | None = None


class HelpRecord(BaseModel):
    titulo: str
    fecha: date | None = None
    hora: str | None = None
    estado: str | None = None
    detalle: str | None = None


Operation = Literal["citas", "agenda", "documentos", "espera", "videoconsultas"]


class QuerySelection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operacion: Operation
    periodo: Literal["proximas", "hoy", "manana", "fecha", "ahora"] | None = None
    estado: Literal["PENDIENTE", "CONFIRMADA", "COMPLETADA", "CANCELADA"] | None = None
    seguimiento: Literal["siguiente", "mas", "todas"] | None = None
    limite: int | None = Field(default=None, ge=1, le=8)

    @model_validator(mode="after")
    def applicable_filters(self) -> Self:
        if self.operacion == "videoconsultas":
            if self.estado or self.seguimiento:
                raise ValueError("La videoconsulta admite período y límite")
        elif self.periodo == "ahora":
            raise ValueError("El período ahora solo aplica a videoconsultas")
        elif self.operacion not in {"citas", "agenda"} and (self.periodo or self.estado):
            raise ValueError("La operación no admite período ni estado de cita")
        return self


class QueryContext(BaseModel):
    operacion: Operation
    filtros: QueryFilters
    solo_actual: bool = False
    citas_video: list[int] = Field(default_factory=list, max_length=8)
    elegir_para_acceder: bool = False
    offset: int = Field(default=0, ge=0, le=40)
    por_aclarar: list[Literal["fecha", "estado"]] = Field(default_factory=list, max_length=2)


class HelpAction(BaseModel):
    tipo: ActionType
    id: str
    etiqueta: str
    filtros: QueryFilters | None = None
    cita_id: int | None = Field(default=None, gt=0)


class QuickAccess(BaseModel):
    acciones: list[HelpAction] = Field(max_length=3)
    tiene_mas: bool = False


class HelpResponse(BaseModel):
    _query: QueryContext | None = PrivateAttr(default=None)
    mensaje: str
    guias: list[Guide] = Field(default_factory=list)
    registros: list[HelpRecord] = Field(default_factory=list)
    fuente: Literal["estatica", "gemini"] = "estatica"
    intencion: HelpIntent = "orientar"
    acciones: list[HelpAction] = Field(default_factory=list)
    tiene_mas: bool = False
    puede_reservar: bool = False
    contexto: str | None = None
    accesos_rapidos: QuickAccess | None = None


class GuideSelection(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    intencion: GuideIntent
    guias: list[str] = Field(max_length=3)
    consulta: QuerySelection | None = None
    introduccion: object = Field(default_factory=lambda: None, json_schema_extra={"type": "string", "maxLength": 130})
