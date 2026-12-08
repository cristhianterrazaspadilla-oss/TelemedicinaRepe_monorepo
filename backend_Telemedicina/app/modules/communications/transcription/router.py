from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from sqlalchemy.orm import Session

from app.core.audio_transcription import get_transcription_provider, transcribe
from app.core.database import get_db
from app.core.provider_errors import ProviderInvalid, ProviderRateLimited, ProviderTimeout, ProviderUnavailable
from app.modules.communications.router import require_virtual_appointment

from .schemas import Captura, Consentimiento, EstadoTranscripcion, ResumenEditado, Revision
from .service import Transcripcion

router = APIRouter(prefix="/citas/{id_cita}/teleconsulta/transcripcion", tags=["CU41 Transcripción"])


def flujo(context=Depends(require_virtual_appointment), db: Session = Depends(get_db)):
    cita, rol, user = context
    return Transcripcion(db, cita, rol, user)


@router.get("", response_model=EstadoTranscripcion)
def estado(cliente: UUID | None = None, transcripcion=Depends(flujo)):
    return transcripcion.estado(cliente)


@router.put("/consentimiento", response_model=EstadoTranscripcion)
def consentimiento(data: Consentimiento, transcripcion=Depends(flujo)):
    return transcripcion.consentimiento(data.acepta, data.cliente)


@router.post("/segmentos", status_code=204)
def segmento(audio: UploadFile = File(...), segmento: UUID = Form(...),
             cliente: UUID = Form(...), epoca: int = Form(..., ge=1),
             secuencia: int = Form(..., ge=1, le=100_000),
             inicio_ms: int = Form(..., ge=0, le=86_400_000),
             duracion_ms: int = Form(..., ge=1, le=20_000),
             incertidumbre_ms: int = Form(..., ge=0, le=4_000),
             transcripcion=Depends(flujo), provider=Depends(get_transcription_provider)):
    key = str(segmento)
    try:
        captura = Captura(secuencia=secuencia, inicio_ms=inicio_ms,
                          duracion_ms=duracion_ms, incertidumbre_ms=incertidumbre_ms)
        estado = transcripcion.admitir_segmento(epoca, cliente, key, captura)
        if estado != "ADMITIDO":
            return Response(status_code=202 if estado == "PENDIENTE" else 204)
        try:
            texto = transcribe(audio, provider)["texto"]
        except (HTTPException, ProviderRateLimited, ProviderTimeout, ProviderUnavailable, ProviderInvalid) as exc:
            transcripcion.resolver_segmento(epoca, cliente, key)
            if isinstance(exc, HTTPException):
                raise
            if isinstance(exc, ProviderRateLimited):
                raise HTTPException(429, "Límite temporal de transcripción") from exc
            if isinstance(exc, ProviderTimeout):
                raise HTTPException(504, "Tiempo de transcripción agotado") from exc
            raise HTTPException(503, "No se pudo transcribir el fragmento") from exc
        if not transcripcion.resolver_segmento(epoca, cliente, key, texto):
            raise HTTPException(409, "El fragmento se descartó o venció antes de guardarse")
        return Response(status_code=204)
    finally:
        audio.file.close()


@router.post("/borrador", response_model=EstadoTranscripcion)
def borrador(transcripcion=Depends(flujo)):
    return transcripcion.borrador()


@router.put("/resumen", response_model=EstadoTranscripcion)
def editar(data: ResumenEditado, transcripcion=Depends(flujo)):
    return transcripcion.editar(data.revision, data.texto)


@router.post("/confirmar", response_model=EstadoTranscripcion)
def confirmar(data: Revision, transcripcion=Depends(flujo)):
    return transcripcion.confirmar(data.revision)
