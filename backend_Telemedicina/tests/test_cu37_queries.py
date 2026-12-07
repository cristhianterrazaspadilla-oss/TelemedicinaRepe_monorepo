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
    ("medico", "agenda", "disponibilidad"), ("recepcion", "fila_panel", "orden de atención"),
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


def test_model_can_interpret_appointment_paraphrase(actors, monkeypatch):
    monkeypatch.setattr(conversational_ai, "select_guides", lambda *_: GuideSelection(
        intencion="consultar", guias=[], consulta=QuerySelection(operacion="citas", periodo="proximas", limite=1),
    ))
    user = "anapaciente1"
    reply = turn(actors, user, "¿A qué hora debo presentarme con el médico?")
    assert reply["intencion"] == "consultar" and reply["fuente"] == "gemini"
    tomorrow = (datetime.now(LOCAL_TZ).date() + timedelta(days=1)).isoformat()
    source = actors.client.get("/api/v1/citas", headers=actors.headers[user], params={
        "fecha": tomorrow, "estado": "PENDIENTE",
    }).json()
    assert [record["hora"] for record in reply["registros"]] == [source["items"][0]["hora_inicio"]] == ["09:00"]
    assert [record["fecha"] for record in reply["registros"]] == [tomorrow]


@pytest.mark.parametrize("state", ["canceladas", "confirmadas", "pendientes", "completadas"])
def test_negated_state_requires_a_positive_filter(actors, monkeypatch, state):
    monkeypatch.setattr(conversational_ai, "select_guides", lambda *_: None)
    reply = turn(actors, "anapaciente1", f"Muéstrame mis citas que no estén {state}")
    assert reply["intencion"] == "aclarar" and reply["contexto"]
    assert not reply["registros"] and not reply["acciones"]


def test_clarify_new_date_and_keep_status(actors, monkeypatch):
    monkeypatch.setattr(conversational_ai, "select_guides", lambda *_: None)
    user = "anapaciente1"
    first = turn(actors, user, "¿Tengo citas el 12/01?")
    assert first["intencion"] == "aclarar" and first["contexto"]
    assert not first["registros"]
    clarified = turn(actors, user, "12 de enero de 2027", first["contexto"])
    assert clarified["intencion"] == "consultar"
    assert clarified["acciones"][0]["filtros"]["fecha"] == "2027-01-12"
    source = actors.client.get("/api/v1/citas", headers=actors.headers[user], params={"fecha": "2027-01-12"}).json()
    assert [row["hora"] for row in clarified["registros"]] == [row["hora_inicio"] for row in source["items"][:2]]

    pending = turn(actors, user, "¿Tengo citas pendientes el 12/01?")
    day = (datetime.now(LOCAL_TZ).date() + timedelta(days=1)).isoformat()
    clarified = turn(actors, user, day, pending["contexto"])
    assert clarified["acciones"][0]["filtros"]["estado"] == "PENDIENTE"
    assert [row["hora"] for row in clarified["registros"]] == ["09:00"]
    assert not turn(actors, "mariopaciente2", day, pending["contexto"])["registros"]
    assert not turn(actors, "elenapaciente3", day, pending["contexto"])["registros"]


def test_clarify_status_without_losing_date(actors, monkeypatch):
    monkeypatch.setattr(conversational_ai, "select_guides", lambda *_: None)
    user = "anapaciente1"
    first = turn(actors, user, "¿Tengo citas canceladas o confirmadas mañana?")
    assert first["intencion"] == "aclarar" and first["contexto"]
    assert not first["registros"]
    clarified = turn(actors, user, "Confirmadas", first["contexto"])
    tomorrow = (datetime.now(LOCAL_TZ).date() + timedelta(days=1)).isoformat()
    assert clarified["acciones"][0]["filtros"]["fecha"] == tomorrow
    assert [row["hora"] for row in clarified["registros"]] == ["10:00"]
    assert [row["estado"] for row in clarified["registros"]] == ["CONFIRMADA"]


@pytest.mark.parametrize(("user", "phrase", "operation"), [
    ("anapaciente1", "¿Puedes anular lo que ya tengo agendado?", "citas"),
    ("anapaciente1", "Mueve mi turno al viernes", "citas"),
    ("anapaciente1", "¿A qué hora debe presentarse otro paciente?", "agenda"),
    ("rosaadmin1", "¿A qué hora debo presentarme con el médico?", "citas"),
    ("mariopaciente2", "12 de enero de 2027", "citas"),
])
def test_untrusted_model_cannot_read_without_scope_or_for_write(actors, monkeypatch, user, phrase, operation):
    def unexpected_read(*_args, **_kwargs):
        pytest.fail("La consulta no está autorizada para este mensaje")

    monkeypatch.setattr(conversational_ai, "select_guides", lambda *_: GuideSelection(
        intencion="consultar", guias=[], consulta=QuerySelection(operacion=operation),
    ))
    monkeypatch.setattr("app.modules.communications.contextual_help.queries._records", unexpected_read)
    response = turn(actors, user, phrase)
    assert response["intencion"] != "consultar" and not response["registros"]
    assert all(action["tipo"] != "reservar" for action in response["acciones"])


def test_payment_and_ambiguous_followup_keep_both_pending_filters(actors, monkeypatch):
    monkeypatch.setattr(conversational_ai, "select_guides", lambda *_: None)
    user = "anapaciente1"
    first = turn(actors, user, "¿Tengo citas sin pagar el 12/01?")
    assert first["intencion"] == "aclarar" and first["contexto"] and not first["registros"]
    tomorrow = (datetime.now(LOCAL_TZ).date() + timedelta(days=1)).isoformat()
    second = turn(actors, user, tomorrow, first["contexto"])
    assert second["intencion"] == "aclarar" and "estado de cita" in second["mensaje"]
    assert not second["registros"]
    resolved = turn(actors, user, "Solo las pendientes", second["contexto"])
    assert resolved["acciones"][0]["filtros"]["fecha"] == tomorrow
    assert [record["hora"] for record in resolved["registros"]] == ["09:00"]


def test_full_read_after_paging_words_does_not_reuse_unrelated_context(actors, monkeypatch):
    monkeypatch.setattr(conversational_ai, "select_guides", lambda *_: None)
    user = "anapaciente1"
    docs = turn(actors, user, "¿Qué documentos tengo disponibles?")
    first = turn(actors, user, "Muéstrame todas mis citas sin pagar", docs["contexto"])
    assert first["intencion"] == "aclarar" and not first["registros"]
    assert "estado del pago" in first["mensaje"]
    resolved = turn(actors, user, "Confirmadas", first["contexto"])
    assert resolved["acciones"][0]["id"] == "mis_citas"
    assert [record["estado"] for record in resolved["registros"]] == ["CONFIRMADA"]


@pytest.mark.parametrize("gemini_available", [True, False])
def test_greeting_with_question_and_signed_context(actors, monkeypatch, gemini_available):
    def provider(payload, _schema):
        assert payload["consulta"] == "que citas tengo manana"
        if gemini_available:
            return GuideSelection(intencion="consultar", guias=[], consulta=QuerySelection(operacion="citas"))
        return None

    monkeypatch.setattr(conversational_ai, "select_guides", provider)
    user = "anapaciente1"
    first = turn(actors, user, "Hola, ¿qué citas tengo mañana?")
    assert first["intencion"] == "consultar" and first["contexto"]
    assert first["fuente"] == ("gemini" if gemini_available else "estatica")
    assert [record["hora"] for record in first["registros"]] == ["09:00", "10:00"]
    greeting = turn(actors, user, "Buenas tardes", first["contexto"])
    assert greeting["intencion"] == "saludar" and greeting["contexto"] == first["contexto"]
    assert not greeting["acciones"] and not greeting["guias"] and not greeting["tiene_mas"]
    options = turn(actors, user, "¿Qué puedes hacer?", greeting["contexto"])
    assert "Puedo consultar tus citas" in options["mensaje"] and options["tiene_mas"]
    assert "¿Qué citas tengo mañana?" in options["mensaje"]
    assert options["contexto"] == first["contexto"]
    listing = turn(actors, user, "¿Y cómo entro?", options["contexto"])
    assert listing["acciones"][0]["filtros"] == first["acciones"][0]["filtros"]


def test_new_user_gets_a_first_step_for_the_current_screen(actors):
    reply = turn(actors, "anapaciente1", "Soy nuevo, ¿cómo empiezo aquí?", screen="mis_citas")
    assert reply["intencion"] == "orientar"
    assert "Mis citas reúne las citas vinculadas a tu ficha" in reply["mensaje"]
    assert "pestaña Próximas" in reply["mensaje"]

@pytest.mark.parametrize(("user", "hours", "destination"), [
    ("anapaciente1", ["09:00", "10:00"], "mis_citas"),
    ("elisamedico1", ["09:00", "10:00", "12:00"], "consultas"),
])
def test_greet_page_and_open_list_for_two_or_three_appointments(actors, monkeypatch, user, hours, destination):
    monkeypatch.setattr(conversational_ai, "select_guides", lambda *_: None)
    first = turn(actors, user, "Hola, ¿qué citas tengo mañana?")
    assert [row["hora"] for row in first["registros"]] == hours[:2]
    tomorrow = (datetime.now(LOCAL_TZ).date() + timedelta(days=1)).isoformat()
    pretty_date = datetime.fromisoformat(tomorrow).strftime("%d/%m/%Y")
    button = first["acciones"][0]
    original = actors.client.get("/api/v1/citas", headers=actors.headers[user], params={"fecha": tomorrow})
    assert original.status_code == 200
    assert [row["hora_inicio"] for row in original.json()["items"]] == hours
    assert button["id"] == destination and button["filtros"]["fecha"] == tomorrow

    greeting = turn(actors, user, "Hola", first["contexto"])
    assert greeting["intencion"] == "saludar" and greeting["contexto"] == first["contexto"]
    assert not greeting["acciones"]
    following = turn(actors, user, "Y la siguiente?", greeting["contexto"])
    assert [row["hora"] for row in following["registros"]] == hours[2:]
    assert following["acciones"] == [button]
    exhausted = following if len(hours) == 2 else turn(actors, user, "Y la siguiente?", following["contexto"])
    assert not exhausted["registros"]
    assert "No hay más citas" in exhausted["mensaje"] and pretty_date in exhausted["mensaje"]
    assert "otra fecha" in exhausted["mensaje"]
    assert exhausted["acciones"] == [button]

    def no_provider(*_):
        pytest.fail("La navegación usa la consulta firmada sin llamar al proveedor")

    monkeypatch.setattr(conversational_ai, "select_guides", no_provider)
    for phrase in ("Ver listado completo", "Abre el listado", "Llévame a la lista completa"):
        opened = turn(actors, user, phrase, exhausted["contexto"])
        assert opened["intencion"] == "abrir" and opened["acciones"] == [button]
        assert not opened["registros"]


def test_open_text_keeps_status_and_empty_search_stays_distinct(actors, monkeypatch):
    monkeypatch.setattr(conversational_ai, "select_guides", lambda *_: None)
    user = "anapaciente1"
    first = turn(actors, user, "¿Tengo citas confirmadas mañana?")
    exhausted = turn(actors, user, "Y la siguiente?", first["contexto"])
    assert "estado «confirmada»" in exhausted["mensaje"]
    opened = turn(actors, user, "Ver listado completo", exhausted["contexto"])
    assert opened["acciones"] == first["acciones"]
    assert opened["acciones"][0]["filtros"]["estado"] == "CONFIRMADA"

    day = (datetime.now(LOCAL_TZ).date() + timedelta(days=100)).isoformat()
    empty = turn(actors, user, f"¿Tengo citas el {day}?")
    assert not empty["registros"] and "No encontré citas" in empty["mensaje"]
    assert "No hay más" not in empty["mensaje"]
    again = turn(actors, user, "Y la siguiente?", empty["contexto"])
    assert "No encontré citas" in again["mensaje"] and again["acciones"] == empty["acciones"]


def test_open_list_requires_its_context_or_the_pending_filter(actors, monkeypatch):
    monkeypatch.setattr(conversational_ai, "select_guides", lambda *_: None)
    user = "anapaciente1"
    first = turn(actors, user, "¿Tengo citas el 12/01?")
    pending = turn(actors, user, "Abre el listado", first["contexto"])
    assert pending["intencion"] == "aclarar"
    assert "¿Qué fecha quieres consultar?" in pending["mensaje"] and not pending["acciones"]
    assert pending["contexto"]
    for owner in (user, "elenapaciente3"):
        # Without a context, or with a context from another clinic, there is no implicit destination.
        reply = turn(actors, owner, "Ver listado completo", first["contexto"] if owner != user else None)
        assert reply["intencion"] == "aclarar" and "¿Qué listado quieres abrir?" in reply["mensaje"]
        assert not reply["acciones"]

@pytest.mark.parametrize(("user", "initial", "guide_id", "terms", "follow_up"), [
    ("anapaciente1", "¿Qué significa estar en lista de espera?", "mi_lista_espera",
     "ofertas que recibas", "¿Y qué hago después?"),
    ("elisamedico1", "¿En qué consiste la agenda?", "agenda", "disponibilidad", "¿Y cómo funciona?"),
    ("anapaciente1", "¿Para qué se usan los documentos?", "mis_documentos", "archivos asociados", "¿Qué hago después?"),
    ("pedroadmin1", "¿De qué manera funciona Agenda?", "agenda", "solicitudes de bloqueo", "¿Y para qué sirve?"),
    ("pedroadmin1", "¿Qué es consumo?", "consumo", "uso de los recursos", "¿Y cómo funciona?"),
    ("rosaadmin1", "¿Qué son los planes comerciales?", "planes", "catálogo comercial", "¿Qué hago después?"),
])
def test_conceptual_questions_and_followups_do_not_query(actors, monkeypatch, user, initial, guide_id, terms, follow_up):
    def unexpected_read(*_):
        pytest.fail("Una explicación debe usar el catálogo sin leer registros")

    monkeypatch.setattr("app.modules.communications.contextual_help.queries._records", unexpected_read)
    first = turn(actors, user, initial)
    assert first["intencion"] == "orientar" and first["guias"][0]["id"] == guide_id
    assert terms in first["mensaje"]
    assert first["guias"][0]["diferencia"] and not first["registros"]
    following = turn(actors, user, follow_up, first["contexto"])
    assert following["guias"][0]["id"] == guide_id and not following["registros"]


@pytest.mark.parametrize(("user", "question", "operation", "card_count"), [
    ("anapaciente1", "¿Tengo alguna solicitud en lista de espera?", "espera", 1),
    ("elisamedico1", "¿Qué tengo en mi agenda mañana?", "agenda", 2),
    ("anapaciente1", "¿Qué documentos tengo disponibles?", "documentos", 2),
])
def test_record_questions_keep_the_registered_read(actors, monkeypatch, user, question, operation, card_count):
    monkeypatch.setattr(conversational_ai, "select_guides", lambda *_: GuideSelection(
        intencion="consultar", guias=[], consulta=QuerySelection(operacion=operation),
    ))
    reply = turn(actors, user, question)
    assert reply["intencion"] == "consultar" and len(reply["registros"]) == card_count


def test_deny_known_report_and_reject_ungrounded_replacements(actors, monkeypatch):
    monkeypatch.setattr(conversational_ai, "select_guides", lambda *_: GuideSelection(
        intencion="orientar", guias=["documentos_panel"], introduccion="Aquí tienes una guía.",
    ))
    for phrase in ("¿Cómo genero un reporte?", "¿Cómo saco un informe estadístico?",
                   "¿Cómo preparo un informe de gestión?"):
        reply = turn(actors, "luciarecepcion1", phrase)
        assert reply["intencion"] == "fuera_de_alcance" and "Reportes" in reply["mensaje"]
        assert not reply["acciones"] and not reply["guias"]
    unknown = turn(actors, "luciarecepcion1", "¿Cómo activo las alertas de recaudación internacional?")
    assert unknown["intencion"] == "aclarar" and not unknown["acciones"]
    monkeypatch.setattr(conversational_ai, "select_guides", lambda *_: GuideSelection(
        intencion="aclarar", guias=["documentos_panel", "agenda"], introduccion="Aquí tienes las opciones.",
    ))
    unknown = turn(actors, "luciarecepcion1", "¿Cómo activo las alertas de recaudación internacional?")
    assert unknown["intencion"] == "aclarar" and not unknown["acciones"]


@pytest.mark.parametrize(("actor", "destinations"), [
    ("pedroadmin1", {"lista_espera"}), ("luciarecepcion1", {"fila_panel", "lista_espera"}),
])
def test_compare_public_purposes_without_granting_access(actors, actor, destinations):
    reply = turn(actors, actor, "¿Qué diferencia hay entre fila virtual y lista de espera?")
    assert "orden de atención de las citas ya programadas" in reply["mensaje"]
    assert "solicitudes de pacientes que esperan un turno" in reply["mensaje"]
    assert {action["id"] for action in reply["acciones"]} == destinations
    assert {guide["id"] for guide in reply["guias"]} == destinations
    assert ("no está disponible" in reply["mensaje"]) == (actor == "pedroadmin1")


def test_quick_access_keeps_query_context_and_uses_permissions(actors, monkeypatch):
    monkeypatch.setattr(conversational_ai, "select_guides", lambda *_: None)
    for user in ("pedroadmin1", "luciarecepcion1"):
        first = turn(actors, user, "¿Qué citas confirmadas hay mañana?")
        assert first["registros"] and first["contexto"]
        opened = turn(actors, user, "", first["contexto"])
        assert opened["contexto"] == first["contexto"] and not opened["acciones"]
        shortcuts = {action["id"] for action in opened["accesos_rapidos"]["acciones"]}
        assert shortcuts and ("reportes" in shortcuts) == (user == "pedroadmin1")
        assert "fila_panel" not in shortcuts
        assert opened["accesos_rapidos"]["tiene_mas"]
        listed = turn(actors, user, "Abre el listado", opened["contexto"])
        assert listed["acciones"] == first["acciones"]


def test_here_prefers_current_screen_and_unknown_reference_is_clarified(actors):
    patient = "anapaciente1"
    previous = turn(actors, patient, "¿Qué significa estar en lista de espera?")
    current = turn(actors, patient, "¿Qué hago aquí?", previous["contexto"], screen="mis_documentos")
    assert current["guias"][0]["id"] == "mis_documentos" and not current["registros"]
    assert "archivos asociados" in current["mensaje"]
    ambiguous = turn(actors, patient, "¿Qué significa?")
    assert ambiguous["intencion"] == "aclarar" and not ambiguous["acciones"]


def test_every_guide_keeps_its_verified_explanatory_sections():
    from app.modules.communications.contextual_help.catalog import CATALOG

    for entry in CATALOG:
        guide = entry.guide
        assert guide.proposito and guide.pasos and guide.requisitos and guide.diferencia, guide.id
