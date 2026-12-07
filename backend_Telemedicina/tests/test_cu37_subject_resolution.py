"""CU37 topic resolution and signed follow-up regressions over the assistant HTTP route."""
import pytest

from app.core import conversational_ai
from app.modules.communications.contextual_help.schemas import GuideSelection, QuerySelection
from test_cu37_cu38_asistente import postgres
from test_cu37_queries import actors, turn


@pytest.mark.parametrize("question", [
    "¿Tengo alguna solicitud en lista de espera?",
    "¿Tengo solicitudes en lista de espera?",
    "Muéstrame mis solicitudes de la lista de espera",
])
def test_waitlist_read_keeps_own_records(actors, monkeypatch, question):
    monkeypatch.setattr(conversational_ai, "select_guides", lambda *_: GuideSelection(
        intencion="orientar", guias=["solicitudes"],
    ))
    ana = turn(actors, "anapaciente1", question)
    mario = turn(actors, "mariopaciente2", question)
    other_clinic = turn(actors, "elenapaciente3", question, ana["contexto"])
    for reply in (ana, mario, other_clinic):
        assert reply["intencion"] == "consultar", reply["mensaje"]
        assert [record["titulo"] for record in reply["registros"]] == ["Solicitud de turno"]
        assert reply["acciones"][0]["id"] == "mi_lista_espera"
    assert len({reply["registros"][0]["fecha"] for reply in (ana, mario, other_clinic)}) == 3

    next_page = turn(actors, "anapaciente1", "¿Y la siguiente?", ana["contexto"])
    assert next_page["intencion"] == "consultar" and not next_page["registros"]
    assert next_page["acciones"][0]["id"] == "mi_lista_espera"
    forged = actors.client.post(
        "/api/v1/asistente/ayuda",
        headers={**actors.headers["anapaciente1"], "X-Tenant-ID": "2"},
        json={"pantalla": "inicio", "mensaje": question, "contexto": ana["contexto"]},
    )
    assert forged.status_code == 403


def test_waitlist_explanation_and_explicit_onboarding_stay_separate(actors, monkeypatch):
    monkeypatch.setattr(conversational_ai, "select_guides", lambda *_: None)

    def unexpected_read(*_):
        pytest.fail("Una explicación, guía o denegación no consulta solicitudes")

    monkeypatch.setattr("app.modules.communications.contextual_help.queries._records", unexpected_read)
    explain = turn(actors, "anapaciente1", "¿Qué significa estar en lista de espera?")
    assert [guide["id"] for guide in explain["guias"]] == ["mi_lista_espera"]
    assert not explain["registros"]

    for phrase in ("¿Cómo reviso una solicitud de ingreso?", "¿Cómo reviso las solicitudes de ingreso?"):
        restricted = turn(actors, "anapaciente1", phrase, explain["contexto"])
        assert restricted["intencion"] == "fuera_de_alcance"
        assert "Solicitudes de ingreso" in restricted["mensaje"] and not restricted["acciones"]
        admin = turn(actors, "rosaadmin1", phrase)
        assert [action["id"] for action in admin["acciones"]] == ["solicitudes"]
        assert not admin["registros"]


def test_initially_empty_waitlist_is_a_valid_read(actors, monkeypatch):
    monkeypatch.setattr(conversational_ai, "select_guides", lambda *_: None)
    monkeypatch.setattr("app.modules.communications.contextual_help.queries.listar_inscripciones",
                        lambda *_args, **_kwargs: (0, []))
    reply = turn(actors, "anapaciente1", "¿Tengo solicitudes en lista de espera?")
    assert reply["intencion"] == "consultar" and not reply["registros"]
    assert "No encontré registros" in reply["mensaje"]
    assert [a["id"] for a in reply["acciones"]] == ["mi_lista_espera"]


@pytest.mark.parametrize("question", [
    "¿Cómo consulto los resultados del laboratorio?",
    "¿Dónde puedo ver los informes del laboratorio?",
    "¿Dónde se consultan los análisis del laboratorio?",
    "Dame acceso a mis resultados de laboratorio",
])
def test_lab_navigation_is_grounded_in_topic_and_role(actors, monkeypatch, question):
    monkeypatch.setattr(conversational_ai, "select_guides", lambda *_: GuideSelection(
        intencion="orientar", guias=["resultados_laboratorio"], introduccion="Aquí tienes esta guía.",
    ))

    def unexpected_read(*_):
        pytest.fail("La guía de laboratorio no concede una lectura de resultados")

    monkeypatch.setattr("app.modules.communications.contextual_help.queries._records", unexpected_read)
    doctor = turn(actors, "elisamedico1", question)
    assert [action["id"] for action in doctor["acciones"]] == ["resultados_laboratorio"], doctor["mensaje"]
    assert doctor["contexto"] and not doctor["registros"]
    follow = turn(actors, "elisamedico1", "y como entro", doctor["contexto"])
    assert follow["intencion"] == "abrir"
    assert [action["id"] for action in follow["acciones"]] == ["resultados_laboratorio"]
    for user in ("anapaciente1", "luciarecepcion1"):
        denied = turn(actors, user, question, doctor["contexto"])
        assert denied["intencion"] == "fuera_de_alcance" and not denied["acciones"]
        assert not turn(actors, user, "y como entro", doctor["contexto"])["acciones"]


@pytest.mark.parametrize("question", ["y como entro", "¿Ya puedo entrar?", "¿Dónde entro?"])
def test_access_reference_without_context_cannot_query_video(actors, monkeypatch, question):
    monkeypatch.setattr(conversational_ai, "select_guides", lambda *_: GuideSelection(
        intencion="consultar", guias=[], consulta=QuerySelection(operacion="videoconsultas"),
    ))
    for context in (None, turn(actors, "elisamedico1", "¿Cómo activo el dispositivo de alertas submarinas?")["contexto"]):
        reply = turn(actors, "elisamedico1", question, context)
        assert reply["intencion"] == "aclarar", reply["mensaje"]
        assert not reply["registros"] and not reply["acciones"] and not reply["contexto"]


def test_new_subject_and_unresolved_topic_supersede_video_context(actors, monkeypatch):
    monkeypatch.setattr(conversational_ai, "select_guides", lambda *_: GuideSelection(
        intencion="consultar", guias=[], consulta=QuerySelection(operacion="videoconsultas"),
    ))
    medico = "elisamedico1"
    video = turn(actors, medico, "¿Tengo videoconsultas próximas?")
    assert video["intencion"] == "consultar" and video["contexto"]
    lab = turn(actors, medico, "¿Dónde entro a los resultados del laboratorio?", video["contexto"])
    assert not lab["registros"]
    assert [action["id"] for action in lab["acciones"]] == ["resultados_laboratorio"]
    follow = turn(actors, medico, "¿Por dónde ingreso?", lab["contexto"])
    assert [action["id"] for action in follow["acciones"]] == ["resultados_laboratorio"]
    assert not follow["registros"]

    unknown = turn(actors, medico, "¿Cómo entro al taller de climatología?", video["contexto"])
    assert unknown["intencion"] == "aclarar" and not unknown["contexto"]
    assert not unknown["registros"] and not unknown["acciones"]
    unresolved = turn(actors, medico, "y como entro", unknown["contexto"])
    assert unresolved["intencion"] == "aclarar"
    assert not unresolved["registros"] and not unresolved["acciones"]
