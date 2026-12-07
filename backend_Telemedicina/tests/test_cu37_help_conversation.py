import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from google.genai import errors as genai_errors
from httpx import ReadTimeout
from jose import jwt
from pydantic import SecretStr

from app.core import conversational_ai
from app.modules.communications.contextual_help import context
from app.modules.communications.contextual_help.router import _reply
from app.modules.communications.contextual_help.schemas import GuideSelection, HelpRequest
from app.modules.communications.contextual_help.service import answer

READ = {"lab_results:read", "documents:read:lab_results"}


@pytest.mark.parametrize(("role", "permissions", "eligible", "expected"), [
    ("paciente", set(), True, ["reservar_consulta", "mis_citas", "mis_documentos"]),
    ("paciente", set(), False, ["mis_citas", "mis_documentos", "especialistas"]),
    ("medico", READ | {"documents:search"}, False, ["agenda", "resultados_laboratorio", "documentos_panel"]),
    ("admin", {"documents:search"}, False, ["reportes", "pacientes_panel", "documentos_panel"]),
    ("recepcion", set(), False, ["consultas", "agenda", "pacientes_panel"]),
    ("global", set(), False, ["panel_global", "clinicas", "solicitudes"]),
])
def test_explicit_discovery_is_authorized_and_paginated(monkeypatch, role, permissions, eligible, expected):
    monkeypatch.setattr(conversational_ai, "select_guides", lambda *_: pytest.fail("Descubrimiento explícito"))
    for options in ({"mensaje": "¿Qué puedes hacer?"}, {"pagina": 0}):
        reply = answer(HelpRequest(pantalla="inicio", **options), role, permissions, can_book=eligible)
        assert reply.intencion == "descubrir"
        assert reply.mensaje.startswith("Puedo explicarte cómo usar")
        assert "Prueba con «¿" in reply.mensaje and "?»" in reply.mensaje
        assert reply.fuente == "estatica"
        assert [action.id for action in reply.acciones] == expected
        assert ("preparar una reserva" in reply.mensaje) == eligible
        assert reply.tiene_mas
    more = answer(HelpRequest(pantalla="inicio", pagina=1), role, permissions, can_book=eligible)
    assert 0 < len(more.acciones) <= 3
    assert set(expected).isdisjoint(action.id for action in more.acciones)


@pytest.mark.parametrize(("message", "intent"), [
    ("", "bienvenida"), ("Hola", "saludar"), ("¡Hola, buenos días!", "saludar"), ("¿Qué tal?", "saludar"),
])
def test_social_replies_have_no_catalog_or_provider_request(monkeypatch, message, intent):
    monkeypatch.setattr(conversational_ai, "select_guides", lambda *_: pytest.fail("Respuesta social local"))
    reply = answer(HelpRequest(pantalla="inicio", mensaje=message), "paciente", set(), can_book=True)
    assert reply.intencion == intent and reply.puede_reservar
    assert reply.fuente == "estatica"
    assert not reply.guias and not reply.acciones and not reply.tiene_mas
    assert "ayudar" in reply.mensaje


def test_semantic_discovery_uses_capabilities_instead_of_the_model_greeting(monkeypatch):
    monkeypatch.setattr(conversational_ai, "select_guides", lambda *_: GuideSelection(
        intencion="descubrir", guias=[], introduccion="Hola, puedo ayudarte.",
    ))
    reply = answer(HelpRequest(pantalla="inicio", mensaje="Cuéntame qué cosas haces para mí"), "admin", set())
    assert reply.intencion == "descubrir" and reply.fuente == "gemini"
    assert "Puedo explicarte" in reply.mensaje and "Reportes" in reply.mensaje
    assert "Hola" not in reply.mensaje
    assert "reportes" in [action.id for action in reply.acciones]


def test_contextual_reference_and_permissions(monkeypatch):
    calls = []

    def guide(payload, _):
        calls.append(payload)
        return GuideSelection(intencion="abrir" if payload["temas_previos"] else "orientar",
                              guias=["resultados_laboratorio"], introduccion="Claro, aquí tienes esta guía.")

    monkeypatch.setattr(conversational_ai, "select_guides", guide)
    scope = (12, "sesion-ficticia", 2, "medico")
    query = HelpRequest(pantalla="inicio", mensaje="¿En qué apartado encuentro los informes de los análisis?")
    first = _reply(query, "medico", READ, scope)
    assert first.fuente == "gemini"
    assert "Abre Resultados de Laboratorio" in first.mensaje
    greeting = _reply(HelpRequest(pantalla="inicio", mensaje="Hola", contexto=first.contexto), "medico", READ, scope)
    assert greeting.contexto == first.contexto and len(calls) == 1
    follow = HelpRequest(pantalla="inicio", mensaje="¿Y cómo entro?", contexto=greeting.contexto)
    second = _reply(follow, "medico", READ, scope)
    assert calls[-1]["temas_previos"] == ["resultados_laboratorio"]
    assert "informes" not in calls[-1]["consulta"]
    assert second.intencion == "abrir"
    assert [action.id for action in second.acciones] == ["resultados_laboratorio"]
    for changed in ((12, "otra-sesion", 2, "medico"), (12, "sesion-ficticia", 3, "medico"),
                    (99, "sesion-ficticia", 2, "medico")):
        assert context.read_topics(first.contexto, changed) == ()
    assert not _reply(follow, "medico", set(), scope).acciones
    expired = jwt.encode({"temas": ["resultados_laboratorio"], "exp": datetime.now(timezone.utc) - timedelta(hours=1)},
                         context._key(scope), algorithm="HS256")
    assert context.read_topics(expired, scope) == ()
    pieces = first.contexto.split(".")
    pieces[-1] = ("x" if pieces[-1][0] != "x" else "y") + pieces[-1][1:]
    assert context.read_topics(".".join(pieces), scope) == ()


def test_ambiguous_follow_up_and_static_fallback(monkeypatch):
    monkeypatch.setattr(conversational_ai, "select_guides", lambda *_: None)
    query = HelpRequest(pantalla="inicio", mensaje="¿Y cómo entro?")
    reply = answer(query, "medico", READ, active_doctor=True,
                   previous_topics=("resultados_laboratorio", "evolucion_laboratorio"))
    assert reply.intencion == "aclarar"
    assert {action.tipo for action in reply.acciones} == {"orientar"}
    assert {action.id for action in reply.acciones} == {"resultados_laboratorio", "evolucion_laboratorio"}
    reply = answer(query, "medico", READ, previous_topics=("resultados_laboratorio",))
    assert reply.fuente == "estatica" and reply.intencion == "abrir"
    assert "no está disponible" in reply.mensaje
    with pytest.raises(HTTPException) as denied:
        answer(HelpRequest(pantalla="inicio", tema="reportes"), "paciente", set())
    assert denied.value.status_code == 403


def test_model_cannot_return_extra_action_or_unverified_prose(monkeypatch, caplog):
    class Response:
        text = '{"intencion":"abrir","guias":["reportes"],"introduccion":"Claro.","url":"https://example.test"}'

    monkeypatch.setattr(conversational_ai.settings, "GEMINI_API_KEY", SecretStr("clave-ficticia"))
    monkeypatch.setattr(conversational_ai, "_request", lambda *_: Response())
    query = HelpRequest(pantalla="inicio", mensaje="reportes")
    result = answer(query, "admin", set())
    assert result.fuente == "estatica"
    assert [action.id for action in result.acciones] == ["reportes"]
    Response.text = '{"intencion":"orientar","guias":["reportes"],"introduccion":"Ingresa al módulo de bancos."}'
    result = answer(query, "admin", set())
    assert result.fuente == "gemini"
    assert result.intencion == "orientar"
    assert "bancos" not in result.mensaje
    assert [action.id for action in result.acciones] == ["reportes"]
    assert "motivo=introduccion_rechazada" in caplog.text


def test_provider_gets_reduced_operational_text(monkeypatch):
    calls = []
    monkeypatch.setattr(conversational_ai, "select_guides", lambda payload, _: calls.append(payload))
    sensitive = HelpRequest(pantalla="inicio", mensaje="Mi diagnóstico está en el informe adjunto")
    assert "sin incluir datos" in answer(sensitive, "paciente", set()).mensaje
    assert not calls
    answer(HelpRequest(pantalla="inicio", mensaje="¿Cómo consulto el resultado 39819 de laboratorio?"),
           "medico", READ)
    assert len(calls) == 1 and "39819" not in calls[0]["consulta"]


def test_booking_intent_is_eligible_and_confirmation_is_not_a_help_action(monkeypatch):
    monkeypatch.setattr(conversational_ai, "select_guides", lambda *_: GuideSelection(
        intencion="reservar", guias=[], introduccion="Claro.",
    ))
    request = HelpRequest(pantalla="inicio", mensaje="Me interesa encontrar un hueco con un pediatra")
    reply = answer(request, "paciente", set(), can_book=True)
    assert reply.intencion == "reservar" and reply.acciones[0].id == "reservar_consulta"
    assert not answer(request, "paciente", set()).acciones
    assert not answer(request, "admin", set()).acciones
    confirmation = request.model_copy(update={"mensaje": "Confirma la reserva"})
    assert answer(confirmation, "paciente", set(), can_book=True).intencion != "reservar"


@pytest.mark.parametrize("introduction", [
    "Hola, puedo ayudarte",
    "¡Hola! ¿En qué puedo ayudarte hoy?",
    "Buenas tardes. Puedo orientarte sobre las funciones disponibles.",
    "Por supuesto, te muestro las opciones disponibles.",
    "Con gusto, te puedo ayudar.",
    "Puedo ayudarte a encontrar la función.",
])
def test_accepts_natural_introductions(monkeypatch, introduction):
    monkeypatch.setattr(conversational_ai, "select_guides", lambda *_: GuideSelection(
        intencion="orientar", guias=["reportes"], introduccion=introduction,
    ))
    response = answer(HelpRequest(pantalla="inicio", mensaje="¿Cómo genero un reporte?"), "admin", set())
    assert response.mensaje.startswith(introduction + " ")
    assert response.fuente == "gemini"
    assert [action.id for action in response.acciones] == ["reportes"]


@pytest.mark.parametrize("introduction", [
    None, 42, {"texto": "Hola"}, "x" * 131, "Hola.\nPuedo ayudarte.",
    "Puedo ayudarte en ejemplo.test", "Confirma la reserva.", "Hola, toma paracetamol.",
    "Hola. Tu clave es secreta.", "Hola. Tendrás acceso a historias clínicas.",
    "Hola [pulsa aquí](https://example.test).",
])
def test_replaces_only_the_introduction_of_a_valid_selection(monkeypatch, caplog, introduction):
    monkeypatch.setattr(conversational_ai.settings, "GEMINI_API_KEY", SecretStr("clave-ficticia"))
    data = {"intencion": "orientar", "guias": ["reportes"]}
    if introduction is not None:
        data["introduccion"] = introduction
    monkeypatch.setattr(conversational_ai, "_request", lambda *_: SimpleNamespace(text=json.dumps(data)))
    response = answer(HelpRequest(pantalla="inicio", mensaje="¿Cómo genero un reporte?"), "admin", set())
    assert response.fuente == "gemini"
    assert response.intencion == "orientar"
    assert response.mensaje.startswith("Aquí tienes una guía. Reportes")
    assert [action.id for action in response.acciones] == ["reportes"]
    assert "motivo=introduccion_rechazada" in caplog.text
    assert "paracetamol" not in caplog.text
    assert "clave-ficticia" not in caplog.text


@pytest.mark.parametrize("field", ["AI_HELP_MODEL", "GEMINI_API_KEY"])
def test_diagnoses_missing_configuration_without_a_request(monkeypatch, caplog, field):
    monkeypatch.setattr(conversational_ai.settings, "GEMINI_API_KEY", SecretStr("clave-ficticia"))
    monkeypatch.setattr(conversational_ai.settings, "AI_HELP_MODEL", "modelo-ficticio")
    monkeypatch.setattr(conversational_ai.settings, field, SecretStr(" ") if field == "GEMINI_API_KEY" else " ")
    monkeypatch.setattr(conversational_ai, "_request", lambda *_: pytest.fail("Llamada inesperada"))
    response = answer(HelpRequest(pantalla="inicio", mensaje="¿Cómo genero un reporte?"), "admin", set())
    assert response.fuente == "estatica"
    assert "no está disponible" in response.mensaje
    assert "motivo=configuracion_ausente" in caplog.text
    assert "clave-ficticia" not in caplog.text


@pytest.mark.parametrize(("error", "reason"), [
    (ReadTimeout("detalle-ficticio"), "timeout"),
    (genai_errors.ClientError(429, {"error": {"message": "detalle-ficticio"}}), "error_proveedor codigo=429"),
    (genai_errors.ServerError(503, {"error": {"message": "detalle-ficticio"}}), "error_proveedor codigo=503"),
    (genai_errors.ServerError(504, {"error": {"message": "detalle-ficticio"}}), "timeout codigo=504"),
])
def test_provider_failures_remain_visible_and_sanitized(monkeypatch, caplog, error, reason):
    monkeypatch.setattr(conversational_ai.settings, "GEMINI_API_KEY", SecretStr("clave-ficticia"))

    def fail(*_):
        raise error

    monkeypatch.setattr(conversational_ai, "_request", fail)
    response = answer(HelpRequest(pantalla="reportes", mensaje="¿Cómo genero un reporte?"), "admin", set())
    assert response.fuente == "estatica"
    assert "no está disponible" in response.mensaje
    assert [action.id for action in response.acciones] == ["reportes"]
    assert "motivo=" + reason in caplog.text
    assert "detalle-ficticio" not in caplog.text
    assert "clave-ficticia" not in caplog.text
    assert "¿Cómo genero un reporte?" not in caplog.text


@pytest.mark.parametrize(("payload", "reason"), [
    ("{contenido no JSON}", "formato_invalido"),
    ('{"intencion":"confirmar","guias":[]}', "intencion_rechazada"),
    ('{"intencion":"abrir","guias":[]}', "intencion_rechazada"),
    ('{"intencion":"reservar","guias":[]}', "intencion_rechazada"),
    ('{"intencion":"abrir","guias":["mis_citas"]}', "ids_rechazados"),
    ('{"intencion":"abrir","guias":["https://example.test"]}', "ids_rechazados"),
    ('{"intencion":"abrir","guias":["reportes","reportes"]}', "ids_rechazados"),
    ('{"intencion":"abrir","guias":["pacientes_panel"]}', "ids_rechazados"),
])
def test_rejected_selection_logs_the_stage_without_exposing_provider_payload(monkeypatch, caplog, payload, reason):
    monkeypatch.setattr(conversational_ai.settings, "GEMINI_API_KEY", SecretStr("clave-ficticia"))
    monkeypatch.setattr(conversational_ai, "_request", lambda *_: SimpleNamespace(text=payload))
    response = answer(HelpRequest(pantalla="reportes", mensaje="¿Cómo genero un reporte?"), "admin", set())
    assert response.fuente == "estatica"
    assert "no está disponible" not in response.mensaje
    assert [action.id for action in response.acciones] == ["reportes"]
    assert "motivo=" + reason in caplog.text
    assert payload not in caplog.text
    assert "introduccion_rechazada" not in caplog.text
