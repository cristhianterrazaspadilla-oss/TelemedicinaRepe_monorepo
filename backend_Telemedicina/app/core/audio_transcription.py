"""Replaceable Groq audio transcription adapter; no database or report access."""

from typing import Protocol

import httpx

from fastapi import HTTPException, Request, UploadFile
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from app.core.config import settings

from app.core.provider_errors import ProviderInvalid, ProviderRateLimited, ProviderTimeout, ProviderUnavailable


GROQ_TRANSCRIPTION_URL = "https://api.groq.com/openai/v1/audio/transcriptions"


class TranscriptionProvider(Protocol):
    def transcribe(self, audio: bytes, filename: str, mime: str) -> str: ...


class GroqTranscriptionProvider:
    def transcribe(self, audio: bytes, filename: str, mime: str) -> str:
        key = settings.GROQ_API_KEY.get_secret_value()
        if not key:
            raise ProviderUnavailable("configuration")
        timeout = min(max(settings.GROQ_TRANSCRIPTION_TIMEOUT_SECONDS, 1.0), 60.0)
        try:
            with httpx.Client(timeout=timeout) as client:
                response = client.post(
                    GROQ_TRANSCRIPTION_URL,
                    headers={"Authorization": f"Bearer {key}"},
                    data={"model": settings.GROQ_TRANSCRIPTION_MODEL,
                          "language": "es", "response_format": "json"},
                    files={"file": (filename, audio, mime)},
                )
        except httpx.TimeoutException as exc:
            raise ProviderTimeout from exc
        except httpx.HTTPError as exc:
            raise ProviderUnavailable from exc
        if response.status_code == 429:
            raise ProviderRateLimited
        if response.status_code >= 400:
            raise ProviderUnavailable
        if len(response.content) > 16384:
            raise ProviderInvalid
        try:
            text = response.json()["text"]
        except (ValueError, KeyError, TypeError) as exc:
            raise ProviderInvalid from exc
        if not isinstance(text, str) or not text.strip() or len(text.strip()) > 1000:
            raise ProviderInvalid
        return text.strip()


def get_transcription_provider() -> TranscriptionProvider:
    return GroqTranscriptionProvider()


MAX_AUDIO_BYTES = 5 * 1024 * 1024
FORMATS = {
    "webm": "audio/webm", "ogg": "audio/ogg",
    "mp4": "audio/mp4", "wav": "audio/wav",
}


def _format(data: bytes) -> str | None:
    if data.startswith(b"\x1a\x45\xdf\xa3") and b"webm" in data[:4096].lower():
        return "webm"
    if data.startswith(b"OggS\x00"):
        return "ogg"
    if len(data) >= 12 and data[4:8] == b"ftyp":
        return "mp4"
    if data.startswith(b"RIFF") and data[8:12] == b"WAVE":
        return "wav"
    return None


def transcribe(audio: UploadFile, provider: TranscriptionProvider) -> dict[str, str]:
    try:
        data = audio.file.read(MAX_AUDIO_BYTES + 1)
    finally:
        audio.file.close()
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "El audio supera el límite de 5 MiB.")
    if not data:
        raise HTTPException(422, "El audio está vacío.")
    kind = _format(data)
    declared = (audio.content_type or "").split(";", 1)[0].lower().strip()
    extension = (audio.filename or "").rsplit(".", 1)[-1].lower()
    if kind is None or declared != FORMATS.get(kind) or extension != kind:
        raise HTTPException(422, "El formato de audio no es válido o no coincide con el archivo.")
    text = provider.transcribe(data, f"dictado.{kind}", FORMATS[kind])
    if not isinstance(text, str) or not text.strip() or len(text.strip()) > 1000:
        raise ProviderInvalid
    return {"texto": text.strip()}


class TranscriptionResponse(BaseModel):
    texto: str


async def transcribe_upload(
    request: Request, audio: UploadFile, provider: TranscriptionProvider,
) -> dict[str, str]:
    form = await request.form()
    if set(form.keys()) != {"audio"} or len(form.getlist("audio")) != 1:
        await audio.close()
        raise HTTPException(422, "Envía únicamente el archivo de audio.")
    try:
        return await run_in_threadpool(transcribe, audio, provider)
    except ProviderRateLimited as exc:
        raise HTTPException(429, "Límite temporal de transcripción. Intenta más tarde.") from exc
    except ProviderTimeout as exc:
        raise HTTPException(504, "La transcripción tardó demasiado. Puedes seguir escribiendo.") from exc
    except ProviderInvalid as exc:
        raise HTTPException(502, "La transcripción no produjo texto válido. Reintenta o escribe la solicitud.") from exc
    except ProviderUnavailable as exc:
        raise HTTPException(503, "Transcripción no disponible. Puedes seguir escribiendo.") from exc
