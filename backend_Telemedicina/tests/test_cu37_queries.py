from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core import conversational_ai
from app.core.database import get_db
from app.main import app
from app.modules.communications.contextual_help.queries import LOCAL_TZ
from app.modules.communications.contextual_help.schemas import GuideSelection, HelpRequest, QuerySelection
from app.modules.communications.contextual_help.service import answer
from scripts.seed_cu37_local import seed
from test_cu37_cu38_asistente import postgres


@pytest.fixture(scope="module")
def actors(postgres):
    with Session(postgres) as db, db.begin():
        seed(db)

    def isolated_db():
        with Session(postgres) as db:
            yield db

    app.dependency_overrides[get_db] = isolated_db
    try:
        client = TestClient(app)
        headers = {}
        for email, role in (("anapaciente1", "paciente"), ("mariopaciente2", "paciente"),
                            ("elenapaciente3", "paciente"), ("elisamedico1", "medico"),
                            ("pedroadmin1", "admin"), ("luciarecepcion1", "recepcion"),
                            ("rosaadmin1", "admin")):
            login = client.post("/auth/login", json={"correo": email + "@telemedicina.com", "password": role + "123"})
            assert login.status_code == 200, login.status_code
            headers[email] = {"Authorization": "Bearer " + login.json()["access_token"]}
        yield SimpleNamespace(client=client, headers=headers)
    finally:
        app.dependency_overrides.pop(get_db, None)


def turn(actors, user, message, context=None, screen="inicio", **kwargs):
    response = actors.client.post("/api/v1/asistente/ayuda", headers=actors.headers[user], json={
        "pantalla": screen, "mensaje": message, "contexto": context, **kwargs,
    })
    assert response.status_code == 200, response.text
    return response.json()


def test_pending_dates_order_followups_and_scoping(actors, monkeypatch):
    calls = []

    def model(payload, _schema):
        calls.append(payload)
        return GuideSelection(intencion="consultar", guias=[], consulta=QuerySelection(operacion="citas"))

    monkeypatch.setattr(conversational_ai, "select_guides", model)
    patient = "anapaciente1"
    first = turn(actors, patient, "¿Cuáles son mis dos próximas citas pendientes?")
    assert first["fuente"] == "gemini"
    assert [record["estado"] for record in first["registros"]] == ["PENDIENTE", "PENDIENTE"]
    assert [record["hora"] for record in first["registros"]] == ["09:00", "09:00"]
    assert first["registros"][0]["fecha"] < first["registros"][1]["fecha"]
    before = first["contexto"]
    after = turn(actors, patient, "¿Y la siguiente?", before)
    assert [record["hora"] for record in after["registros"]] == ["11:00"]
    assert calls[-1]["operacion_previa"] == "citas"
    assert calls[-1]["consulta"] == "y la siguiente"
    assert "registro" not in str(calls[-1].keys())
    tomorrow = turn(actors, patient, "¿Y mañana?", before)
    assert [record["hora"] for record in tomorrow["registros"]] == ["09:00"]
    assert tomorrow["acciones"][0]["filtros"]["estado"] == "PENDIENTE"
    assert tomorrow["acciones"][0]["filtros"]["fecha"] == first["registros"][0]["fecha"]
    opened = turn(actors, patient, "¿Y cómo entro?", tomorrow["contexto"])
    assert opened["acciones"][0]["filtros"] == tomorrow["acciones"][0]["filtros"]
    more = turn(actors, patient, "Muéstrame más", before)
    assert [record["hora"] for record in more["registros"]] == ["11:00"]
    all_rows = turn(actors, patient, "Muéstrame todas", before)
    assert len(all_rows["registros"]) == 3
    assert not turn(actors, "mariopaciente2", "¿Y la siguiente?", before)["registros"]
    assert not turn(actors, "elenapaciente3", "¿Y la siguiente?", before)["registros"]
    own_rival = turn(actors, "mariopaciente2", "Muéstrame mis próximas citas")
    assert [record["hora"] for record in own_rival["registros"]] == ["12:00"]


def test_domain_reads_and_fallback(actors, monkeypatch):
    monkeypatch.setattr(conversational_ai, "select_guides", lambda *_: None)
    doctor = turn(actors, "elisamedico1", "¿Qué hay en mi agenda mañana?")
    assert doctor["intencion"] == "consultar"
    assert doctor["fuente"] == "estatica"
    assert [record["hora"] for record in doctor["registros"]] == ["09:00", "10:00"]
    assert doctor["acciones"][0]["id"] == "consultas"
    staff = turn(actors, "luciarecepcion1", "¿Cuáles son las próximas citas de la clínica?")
    assert staff["intencion"] == "aclarar"
    assert "fecha" in staff["mensaje"]
    filtered = turn(actors, "luciarecepcion1", "Mañana", staff["contexto"])
    assert [record["hora"] for record in filtered["registros"]] == ["09:00", "10:00"]
    other = turn(actors, "elenapaciente3", "Tengo consultas mañana")
    assert [record["hora"] for record in other["registros"]] == ["08:00"]
    docs = turn(actors, "anapaciente1", "¿Qué documentos tengo disponibles?")
    assert [record["titulo"] for record in docs["registros"]] == ["Certificado", "Receta"]
    assert list(docs["registros"][0].keys()) == ["titulo", "fecha", "hora", "estado", "detalle"]
    more = turn(actors, "anapaciente1", "¿Y el siguiente?", docs["contexto"])
    assert [record["titulo"] for record in more["registros"]] == ["Resultado de laboratorio"]
    staff_docs = turn(actors, "luciarecepcion1", "Dame 8 documentos recientes")
    assert [record["titulo"] for record in staff_docs["registros"]] == ["Certificado", "Receta", "Orden de laboratorio"]
    wait = turn(actors, "anapaciente1", "Dame un resumen de mi lista de espera")
    assert len(wait["registros"]) == 1 and wait["acciones"][0]["id"] == "mi_lista_espera"
    assert not turn(actors, "rosaadmin1", "Dame documentos recientes")["registros"]


def test_invalid_model_and_date_are_not_authority(actors, monkeypatch):
    monkeypatch.setattr(conversational_ai, "select_guides", lambda *_: GuideSelection(
        intencion="consultar", guias=[], consulta=QuerySelection(operacion="documentos"),
    ))
    reply = turn(actors, "anapaciente1", "¿Cuáles son mis dos próximas citas pendientes?")
    assert reply["fuente"] == "estatica" and len(reply["registros"]) == 2
    reply = turn(actors, "anapaciente1", "¿Tengo citas el 12/01?")
    assert reply["intencion"] == "aclarar" and not reply["registros"]
    reply = turn(actors, "anapaciente1", "Cancela mis citas")
    assert not reply["registros"] and all(action["tipo"] != "reservar" for action in reply["acciones"])
    future = (datetime.now(LOCAL_TZ).date() + timedelta(days=100)).isoformat()
    reply = turn(actors, "anapaciente1", f"¿Tengo citas el {future}?")
    assert "No encontré citas" in reply["mensaje"] and not reply["registros"]


@pytest.mark.parametrize(("role", "screen", "purpose"), [
    ("global", "planes", "catálogo comercial"), ("admin", "roles_panel", "perfiles de acceso"),
    ("medico", "agenda", "disponibilidad"), ("recepcion", "fila_panel", "orden operativo"),
    ("paciente", "mis_citas", "ficha"),
])
def test_verified_current_screen_and_navigation(role, screen, purpose):
    response = answer(HelpRequest(pantalla=screen, mensaje="Soy nuevo, ¿cómo empiezo aquí?"), role, set())
    assert purpose in response.mensaje
    assert response.guias[0].id == screen and response.acciones[0].id == screen


def test_comparison_and_permission():
    response = answer(HelpRequest(pantalla="agenda", mensaje="¿Qué diferencia hay entre agenda y citas?"),
                      "medico", set())
    assert [action.id for action in response.acciones] == ["agenda", "consultas"]
    assert "disponibilidad" in response.mensaje and "citas ya registradas" in response.mensaje
    with pytest.raises(HTTPException) as denied:
        answer(HelpRequest(pantalla="mi_lista_espera", mensaje="¿Para qué sirve esta pantalla?"), "paciente", set())
    assert denied.value.status_code == 403
