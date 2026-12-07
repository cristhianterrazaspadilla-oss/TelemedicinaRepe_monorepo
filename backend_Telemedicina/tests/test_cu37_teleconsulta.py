from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import conversational_ai
from app.modules.appointments.agenda.service import ZONA_AGENDA
from app.modules.appointments.models import Cita, Medico
from app.modules.auth.models import Usuario
from app.modules.communications import teleconsulta_access
from app.modules.communications.contextual_help.schemas import GuideSelection, QuerySelection
from app.modules.communications.models import SesionTeleconsulta
from app.modules.medical_records.models import Paciente
from test_cu37_cu38_asistente import postgres
from test_cu37_queries import actors, turn


def test_cu37_cu15_http_access_and_signaling(actors, postgres, monkeypatch):
    when = datetime(2027, 2, 19, 9, 15, tzinfo=ZONA_AGENDA)
    monkeypatch.setattr(teleconsulta_access, "ahora_local", lambda: when)
    calls = []

    def select_video(payload, _):
        calls.append(payload)
        return GuideSelection(intencion="consultar", guias=[], consulta=QuerySelection(operacion="videoconsultas"))

    monkeypatch.setattr(conversational_ai, "select_guides", select_video)
    Ana, Elisa, Mario, Elena, Pedro = (
        "anapaciente1", "elisamedico1", "mariopaciente2", "elenapaciente3", "pedroadmin1"
    )
    with Session(postgres) as db, db.begin():
        patient = db.scalar(select(Paciente).where(Paciente.nombres == "Anapaciente1"))
        doctor = db.scalar(select(Medico).join(Usuario, Medico.id_usuario == Usuario.id_usuario)
                           .where(Usuario.nombres == "Elisamedico1"))

        def appointment(start, end, status="CONFIRMADA", mode="TELEMEDICINA"):
            return Cita(id_clinica=patient.id_clinica, id_medico=doctor.id_medico, id_paciente=patient.id_paciente,
                        fecha_cita=when.date(), hora_inicio=start, hora_fin=end, estado=status,
                        modalidad=mode, tipo_consulta=mode)

        rows = [appointment("09:00", "10:00"), appointment("10:30", "11:00", "PENDIENTE"),
                appointment("11:30", "12:00"), appointment("13:00", "14:00", mode="PRESENCIAL")]
        db.add_all(rows)
        db.flush()
        current, pending, later, onsite = [row.id_cita for row in rows]

    request = actors.client.request

    def http(actor, method, id_cita, suffix="teleconsulta/acceso", **kw):
        return request(method, f"/api/v1/citas/{id_cita}/{suffix}", headers=actors.headers[actor], **kw)

    def presence(actor, id_cita, role, connected=True):
        return http(actor, "POST", id_cita, "presencia", json={"rol": role, "conectado": connected})

    result = turn(actors, Ana, "¿Tengo una videoconsulta próxima?")
    assert result["fuente"] == "gemini"
    assert len(result["registros"]) == 3 and not result["acciones"]
    assert "Indica el número" in result["mensaje"]
    assert "Elisamedico1" in result["registros"][0]["titulo"]
    assert "Elisamedico1" not in str(calls[-1])
    assert "Anapaciente1" not in str(calls[-1])
    assert "privad" not in str(calls[-1])
    doctor_result = turn(actors, Elisa, "¿Tengo una videoconsulta ahora?")
    assert doctor_result["mensaje"].startswith("Sí") and not doctor_result["acciones"]
    assert "Anapaciente1" in doctor_result["registros"][0]["titulo"]
    opened = turn(actors, Elisa, "Abre mi videoconsulta", doctor_result["contexto"])
    assert [(a["id"], a["cita_id"]) for a in opened["acciones"]] == [("teleconsulta_medico", current)]
    monkeypatch.setattr(conversational_ai, "select_guides", lambda *_: None)
    fallback = turn(actors, Ana, "¿Y cómo entro?", result["contexto"])
    assert fallback["fuente"] == "estatica" and not fallback["acciones"]
    assert "Cuál" in fallback["mensaje"]
    first = turn(actors, Ana, "La primera", fallback["contexto"])
    assert [a["cita_id"] for a in first["acciones"]] == [current]
    assert "No hay presencia reciente" in first["mensaje"]
    second = turn(actors, Ana, "La segunda", fallback["contexto"])
    assert not second["acciones"] and "pendiente" in second["mensaje"]
    third = turn(actors, Ana, "La tercera", result["contexto"])
    assert not third["acciones"] and third["mensaje"].startswith("Sí")
    future = turn(actors, Ana, "¿Ya puedo entrar?", third["contexto"])
    assert not future["acciones"] and "comenzar el horario" in future["mensaje"]
    assert "médico está conectado" not in future["mensaje"]
    direct = turn(actors, Elisa, "Abre mi videoconsulta")
    assert len(direct["registros"]) == 3 and "Cuál" in direct["mensaje"]
    assert not turn(actors, Mario, "¿Ya puedo entrar?", result["contexto"])["registros"]
    assert not turn(actors, Pedro, "¿Tengo una videoconsulta próxima?")["registros"]
    assert not turn(actors, Ana, "¿Cómo funciona una videoconsulta?")["registros"]
    assert http(Ana, "GET", current).json()["acceso"] == "DISPONIBLE"
    assert http(Ana, "GET", pending).json()["acceso"] == "PENDIENTE"
    assert http(Elisa, "GET", later).json()["acceso"] == "ANTES_DEL_HORARIO"
    assert all(http(actor, "GET", current).status_code == 404 for actor in (Mario, Elena, Pedro))
    assert http(Ana, "GET", onsite).status_code == 404
    assert http(Ana, "GET", "CITA-42", "webrtc/signal?para=PACIENTE").status_code == 422
    with Session(postgres) as db:
        assert db.scalar(select(SesionTeleconsulta).where(SesionTeleconsulta.id_cita == current)) is None

    signal = {"de": "DOCTOR", "para": "PACIENTE", "tipo": "OFFER", "data": {"sdp": "ficticia"}}
    assert presence(Ana, current, "DOCTOR").status_code == 403
    assert presence(Ana, pending, "PACIENTE").status_code == 409
    assert http(Elisa, "POST", current, "webrtc/signal", json=signal).status_code == 409
    assert presence(Elisa, current, "DOCTOR").status_code == 200
    ready = turn(actors, Ana, "¿Ya puedo entrar?", first["contexto"])
    assert "El médico está conectado a esta sala." in ready["mensaje"]
    assert ready["acciones"][0]["cita_id"] == current
    assert set(ready["acciones"][0]) == {"tipo", "id", "etiqueta", "filtros", "cita_id"}
    assert presence(Ana, current, "PACIENTE").json()["estado"] == "EN_CURSO"
    assert http(Elisa, "POST", current, "webrtc/signal", json=signal).status_code == 200
    assert http(Ana, "GET", current, "webrtc/signal?para=PACIENTE").json()[0]["tipo"] == "OFFER"
    assert http(Ana, "GET", later, "webrtc/signal?para=PACIENTE").json() == []
    assert http(Ana, "POST", current, "webrtc/signal", json=signal).status_code == 403
    assert http(Mario, "GET", current, "webrtc/signal?para=PACIENTE").status_code == 404
    assert presence(Ana, current, "FINALIZAR", False).status_code == 403
    assert presence(Elisa, current, "FINALIZAR", False).json()["estado"] == "FINALIZADA"
    assert http(Ana, "GET", current, "presencia").json()["estado"] == "FINALIZADA"
    assert http(Ana, "GET", current).json()["acceso"] == "FINALIZADA"
    closed = turn(actors, Ana, "¿Ya puedo entrar?", first["contexto"])
    assert "ya finalizó" in closed["mensaje"] and not closed["acciones"]
    next_ones = turn(actors, Ana, "¿Tengo una videoconsulta próxima?")
    assert [row["hora"] for row in next_ones["registros"]] == ["10:30", "11:30"]
    off = turn(actors, Ana, "¿Tengo una videoconsulta el 20 de febrero de 2027?")
    assert not off["registros"] and "No encontré" in off["mensaje"]
    assert presence(Ana, current, "PACIENTE").status_code == 409
    with Session(postgres) as db, db.begin():
        db.get(Cita, later).estado = "CANCELADA"
    assert http(Elisa, "GET", later).json()["acceso"] == "NO_DISPONIBLE"
    assert presence(Elisa, later, "DOCTOR").status_code == 409
    monkeypatch.setattr(teleconsulta_access, "ahora_local", lambda: when + timedelta(hours=3))
    with Session(postgres) as db, db.begin():
        db.get(Cita, later).estado = "CONFIRMADA"
    assert http(Elisa, "GET", later).json()["acceso"] == "FUERA_DE_HORARIO"
