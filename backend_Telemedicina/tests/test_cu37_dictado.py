from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.audio_transcription import get_transcription_provider
from app.modules.auth.dependencies import get_current_user
from app.modules.communications.contextual_help.router import router
from test_cu22_transcription import FakeTranscription, WAV


def test_assistant_dictation_only_transcribes(monkeypatch):
    server = FastAPI()
    server.include_router(router)
    provider = FakeTranscription()
    provider.output = "Confirma la reserva"
    server.dependency_overrides[get_transcription_provider] = lambda: provider
    client = TestClient(server)
    path = "/api/v1/asistente/transcribir"
    files = {"audio": ("dictado.wav", WAV, "audio/wav")}
    assert client.post(path, files=files).status_code in {401, 403}
    assert not provider.calls

    server.dependency_overrides[get_current_user] = object

    def must_not_run(*_args, **_kwargs):
        raise AssertionError("La transcripción no puede iniciar un turno ni una reserva.")

    monkeypatch.setattr("app.modules.communications.contextual_help.router.answer", must_not_run)
    monkeypatch.setattr("app.modules.appointments.conversational_booking.service.confirm", must_not_run)
    assert client.post(path, files=files, data={"contexto": "ajeno"}).status_code == 422
    assert not provider.calls
    assert client.post(path, files=files).json() == {"texto": "Confirma la reserva"}
    assert len(provider.calls) == 1
    provider.output = ""
    assert client.post(path, files=files).status_code == 502
