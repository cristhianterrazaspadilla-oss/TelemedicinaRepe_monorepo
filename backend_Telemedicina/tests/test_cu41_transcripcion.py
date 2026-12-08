from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Event
from uuid import uuid4

from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audio_transcription import get_transcription_provider
from app.core.config import settings
from app.main import app
from app.modules.appointments.agenda.service import ZONA_AGENDA
from app.modules.appointments.models import Cita, Medico
from app.modules.auth.models import Usuario
from app.modules.communications import teleconsulta_access
from app.modules.communications.transcription import service
from app.modules.medical_records.models import Paciente
from test_cu22_transcription import FakeTranscription, WAV
from test_cu37_cu38_asistente import postgres
from test_cu37_queries import actors


def test_consentimiento_segmentos_y_publicacion_autorizada(actors, postgres, monkeypatch):
    when = datetime(2027, 2, 19, 9, 15, tzinfo=ZONA_AGENDA)
    monkeypatch.setattr(teleconsulta_access, "ahora_local", lambda: when)
    clock = [when]
    monkeypatch.setattr(service, "ahora_local", lambda: clock[0])
    monkeypatch.setattr(settings, "TELECONSULTA_TRANSCRIPTION_ENABLED", True)
    monkeypatch.setattr(settings, "GROQ_API_KEY", SecretStr("ficticia"))

    patient, doctor = "anapaciente1", "elisamedico1"
    with Session(postgres) as db, db.begin():
        person = db.scalar(select(Paciente).where(Paciente.nombres == "Anapaciente1"))
        medic = db.scalar(select(Medico).join(Usuario).where(Usuario.nombres == "Elisamedico1"))
        cita = Cita(id_clinica=person.id_clinica, id_medico=medic.id_medico, id_paciente=person.id_paciente,
                    fecha_cita=when.date(), hora_inicio="09:00", hora_fin="10:00", estado="CONFIRMADA",
                    modalidad="TELEMEDICINA", tipo_consulta="TELEMEDICINA")
        db.add(cita)
        db.flush()
        base = f"/api/v1/citas/{cita.id_cita}"

    def http(actor, method="GET", part="", base_path="/teleconsulta/transcripcion", **kwargs):
        return actors.client.request(method, f"{base}{base_path}{part}", headers=actors.headers[actor], **kwargs)

    def presence(actor, role, connected=True):
        return http(actor, "POST", base_path="/presencia", json={"rol": role, "conectado": connected})

    def consent(actor, lease, accepts=True):
        return http(actor, "PUT", "/consentimiento", json={"acepta": accepts, "cliente": lease})

    def upload(actor, lease, epoch, key, *, sequence=1, start=100, audio=WAV):
        return http(actor, "POST", "/segmentos", files={"audio": ("audio.wav", audio, "audio/wav")},
                    data={"epoca": str(epoch), "cliente": lease, "segmento": key, "secuencia": str(sequence),
                          "inicio_ms": str(start), "duracion_ms": "500", "incertidumbre_ms": "200"})

    provider = FakeTranscription()
    provider.output = "Intervención ficticia"
    monkeypatch.setitem(app.dependency_overrides, get_transcription_provider, lambda: provider)
    drafts = []
    monkeypatch.setattr(service, "generar", lambda segments: drafts.append(segments) or "Borrador ficticio")
    patient_lease, doctor_lease = str(uuid4()), str(uuid4())
    key = str(uuid4())
    assert presence(doctor, "DOCTOR").status_code == 200
    assert presence(patient, "PACIENTE").status_code == 200
    clock[0] += timedelta(seconds=10)
    assert http("mariopaciente2").status_code == http("elenapaciente3").status_code == 404
    first = consent(doctor, doctor_lease).json()
    assert not first["activa"]
    assert upload(doctor, doctor_lease, first["epoca"], key).status_code == 409
    active = consent(patient, patient_lease).json()
    assert active["activa"]
    epoch = active["epoca"]
    assert upload(doctor, patient_lease, epoch, key).status_code == 409
    assert not http(patient).json()["captura_propia"]
    assert http(patient, params={"cliente": patient_lease}).json()["captura_propia"]
    assert upload(doctor, doctor_lease, epoch, key, start=80_000).status_code == 422
    # La voz que se capturó más tarde llega primero.
    assert upload(doctor, doctor_lease, epoch, key, start=400).status_code == 204
    assert upload(doctor, doctor_lease, epoch, key, start=400).status_code == 204
    assert upload(doctor, doctor_lease, epoch, str(uuid4()), start=400).status_code == 409
    assert upload(patient, patient_lease, epoch, key).status_code == 204
    assert len(provider.calls) == 2
    assert not http(patient).json()["segmentos"]

    class DelayedProvider:
        def __init__(self):
            self.started = Event()
            self.release = Event()
            self.calls = 0

        def transcribe(self, audio, filename, mime):
            self.calls += 1
            self.started.set()
            if not self.release.wait(10):
                raise AssertionError("El ensayo no liberó el proveedor")
            return "Texto que llega después"

    delayed = DelayedProvider()
    monkeypatch.setitem(app.dependency_overrides, get_transcription_provider, lambda: delayed)
    pending_key = str(uuid4())
    with ThreadPoolExecutor(1) as pool:
        pending = pool.submit(upload, doctor, doctor_lease, epoch, pending_key, sequence=2, start=2000)
        try:
            assert delayed.started.wait(5)
            assert upload(doctor, doctor_lease, epoch, pending_key, sequence=2, start=2000).status_code == 202
            assert http(doctor).json()["pendientes"] == 1
            assert not consent(patient, patient_lease, False).json()["activa"]
        finally:
            delayed.release.set()
        assert pending.result().status_code == 409
    assert delayed.calls == 1
    assert http(doctor).json()["faltantes"] == 1
    assert upload(doctor, doctor_lease, epoch, str(uuid4()), sequence=3).status_code == 409

    # Otro dispositivo solicita consentimiento con la misma identidad. El dispositivo anterior pierde la captura.
    new_lease = str(uuid4())
    new_epoch = consent(patient, new_lease).json()["epoca"]
    assert http(patient, params={"cliente": new_lease}).json()["captura_propia"]
    assert not http(patient, params={"cliente": patient_lease}).json()["captura_propia"]
    assert upload(patient, patient_lease, new_epoch, str(uuid4()), sequence=2).status_code == 409

    delayed = DelayedProvider()
    monkeypatch.setitem(app.dependency_overrides, get_transcription_provider, lambda: delayed)
    closing_key = str(uuid4())
    with ThreadPoolExecutor(1) as pool:
        pending = pool.submit(upload, patient, new_lease, new_epoch, closing_key, start=3000)
        try:
            assert delayed.started.wait(5)
            assert presence(doctor, "FINALIZAR", False).json()["estado"] == "FINALIZADA"
            assert presence(doctor, "FINALIZAR", False).json()["estado"] == "FINALIZADA"
            assert http(doctor).json()["pendientes"] == 1
            assert http(doctor, "POST", "/borrador").status_code == 409
            assert upload(patient, new_lease, new_epoch, str(uuid4()), sequence=2).status_code == 409
        finally:
            delayed.release.set()
        assert pending.result().status_code == 204
    assert upload(patient, new_lease, new_epoch, closing_key, start=3000).status_code == 204
    assert delayed.calls == 1

    assert http(patient, "POST", "/borrador").status_code == 403
    transcript = http(patient).json()
    assert transcript["parcial"] and transcript["faltantes"] == 1 and transcript["pendientes"] == 0
    segments = transcript["segmentos"]
    assert [(s["rol"], s["inicio_ms"], s["secuencia"]) for s in segments] == [
        ("PACIENTE", 100, 1), ("DOCTOR", 400, 1), ("PACIENTE", 3000, 1),
    ]
    assert [s["solapamiento"] for s in segments] == [True, True, False]
    assert http(doctor, "POST", "/borrador").json()["resumen"] == "Borrador ficticio"
    assert http(doctor, "POST", "/borrador").status_code == 200 and len(drafts) == 1
    assert [item["id"] for item in drafts[0]] == [item["id"] for item in segments]
    assert http(patient).json()["resumen"] is None
    edited = http(doctor, "PUT", "/resumen", json={"revision": 1, "texto": "Versión revisada"}).json()
    revision = edited["revision"]
    assert revision == 2
    assert http(patient, "POST", "/confirmar", json={"revision": revision}).status_code == 403
    assert http(doctor, "POST", "/confirmar", json={"revision": 1}).status_code == 409
    published = http(doctor, "POST", "/confirmar", json={"revision": revision}).json()
    assert published["confirmado_por"]
    assert http(doctor, "POST", "/confirmar", json={"revision": revision}).json() == published
    assert http(patient).json()["resumen"] == "Versión revisada"
    assert http(doctor, "PUT", "/resumen", json={"revision": revision, "texto": "Otra versión"}).status_code == 409



def test_expiracion_no_bloquea_el_resumen():
    from app.modules.communications.transcription.timeline import PLAZO_PROVEEDOR, ordenar, resultado

    now = datetime(2027, 2, 19, 9, 15, tzinfo=ZONA_AGENDA)
    legacy = {"id": "anterior", "rol": "PACIENTE", "fecha": now.isoformat(), "texto": "Texto disponible"}
    pending = {"id": "pendiente", "rol": "DOCTOR", "fecha": now.isoformat(), "estado": "PENDIENTE"}
    assert resultado(pending, now) == "PENDIENTE"
    assert resultado(pending, now + PLAZO_PROVEEDOR) == "FALTANTE"
    assert [s["id"] for s in ordenar([pending, legacy], now, now + PLAZO_PROVEEDOR)] == ["anterior"]



def test_ice_autenticado_omite_turn_incompleto(actors, monkeypatch):
    path = "/api/v1/citas/teleconsulta/config"
    patient = actors.headers["anapaciente1"]
    assert actors.client.get(path).status_code == 401

    monkeypatch.setattr(settings, "WEBRTC_STUN_SERVER", "stun:localhost:3478")
    monkeypatch.setattr(settings, "WEBRTC_TURN_SERVER", "turn:localhost:3478")
    monkeypatch.setattr(settings, "WEBRTC_TURN_USERNAME", "ficticio")
    monkeypatch.setattr(settings, "WEBRTC_TURN_CREDENTIAL", " ")
    response = actors.client.get(path, headers=patient)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "private, no-store"
    assert response.json()["iceServers"] == [{"urls": ["stun:localhost:3478"]}]
    monkeypatch.setattr(settings, "WEBRTC_TURN_CREDENTIAL", "ficticia")
    assert actors.client.get(path, headers=patient).json()["iceServers"][-1]["urls"] == ["turn:localhost:3478"]
