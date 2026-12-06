from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from jose import jwt

from app.core import conversational_ai
from app.modules.communications.contextual_help import context
from app.modules.communications.contextual_help.router import _reply
from app.modules.communications.contextual_help.schemas import GuideSelection, HelpRequest
from app.modules.communications.contextual_help.service import answer

READ = {"lab_results:read", "documents:read:lab_results"}


@pytest.mark.parametrize(("role", "permissions", "eligible", "expected"), [
    ("paciente", set(), True, ["reservar_consulta", "mis_citas", "mis_documentos"]),
    ("paciente", set(), False, ["mis_citas", "mis_documentos", "especialistas"]),
    ("medico", READ, False, ["agenda", "resultados_laboratorio", "documentos_panel"]),
    ("admin", set(), False, ["reportes", "pacientes_panel", "documentos_panel"]),
    ("recepcion", set(), False, ["consultas", "agenda", "pacientes_panel"]),
    ("global", set(), False, ["panel_global", "clinicas", "solicitudes"]),
])
def test_greeting_and_discovery(monkeypatch, role, permissions, eligible, expected):
    monkeypatch.setattr(conversational_ai, "select_guides", lambda *_: GuideSelection(
        intencion="descubrir", guias=[], introduccion="Hola. Puedo mostrar estas opciones.",
    ))
    for question in ("Hola", "¿Qué puedes hacer?"):
        reply = answer(HelpRequest(pantalla="inicio", mensaje=question), role, permissions, can_book=eligible)
        assert reply.mensaje.startswith("Hola")
        assert reply.fuente == "gemini"
        assert [action.id for action in reply.acciones] == expected
    if reply.tiene_mas:
        more = answer(HelpRequest(pantalla="inicio", pagina=1), role, permissions, can_book=eligible)
        assert 0 < len(more.acciones) <= 3
        assert set(expected).isdisjoint(action.id for action in more.acciones)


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
    follow = HelpRequest(pantalla="inicio", mensaje="¿Y cómo entro?", contexto=first.contexto)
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


def test_model_cannot_return_extra_action_or_unverified_prose(monkeypatch):
    class Response:
        text = '{"intencion":"abrir","guias":["reportes"],"introduccion":"Claro.","url":"https://example.test"}'

    monkeypatch.setattr(conversational_ai, "_generate", lambda *_: Response())
    query = HelpRequest(pantalla="inicio", mensaje="reportes")
    result = answer(query, "admin", set())
    assert result.fuente == "estatica"
    assert [action.id for action in result.acciones] == ["reportes"]
    Response.text = '{"intencion":"orientar","guias":["reportes"],"introduccion":"Ingresa al módulo de bancos."}'
    assert answer(query, "admin", set()).fuente == "estatica"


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
