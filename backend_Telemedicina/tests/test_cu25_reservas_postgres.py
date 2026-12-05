import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date, time
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

from app.core.database import Base
from app.main import app  # noqa: F401 - registra todos los modelos
from app.modules.appointments.consultas import service
from app.modules.appointments.consultas.schemas import CitaCreate, CitaUpdate
from app.modules.appointments.doctor_entity_links.models import VinculacionMedicoEntidad
from app.modules.appointments.models import Cita, HorarioMedico, Medico, ServicioMedico
from app.modules.auth.models import Clinica, Rol, Usuario
from app.modules.medical_records.models import Paciente


FECHA = date(2027, 1, 12)


@pytest.fixture
def postgres(monkeypatch):
    url = os.environ.get("TEST_CU25_POSTGRES_URL")
    if not url:
        pytest.skip("Configura TEST_CU25_POSTGRES_URL con PostgreSQL aislado local")
    parsed = make_url(url)
    assert parsed.get_backend_name() == "postgresql" and parsed.host in {"localhost", "127.0.0.1", "::1"}
    schema = "cu25_" + uuid4().hex
    engine = create_engine(url, connect_args={
        "options": f"-csearch_path={schema} -cstatement_timeout=8000"
    })
    with engine.begin() as conn:
        conn.execute(CreateSchema(schema))
        Base.metadata.create_all(conn)
    hooks = "app.modules.communications.notificaciones.hooks"
    monkeypatch.setattr(f"{hooks}.notificar_cita_creada", lambda *_: None)
    monkeypatch.setattr(f"{hooks}.notificar_cita_actualizada", lambda *_, **__: None)
    try:
        _seed(engine)
        yield engine
    finally:
        with engine.begin() as conn:
            conn.execute(DropSchema(schema, cascade=True))
        engine.dispose()


def _seed(engine):
    with Session(engine) as db, db.begin():
        db.add_all([Clinica(id_clinica=i, nombre=f"Clínica {i}") for i in (1, 2)])
        db.flush()
        db.add_all([
            Rol(id_rol=31, id_clinica=1, nombre="ADMIN"),
            Rol(id_rol=32, id_clinica=2, nombre="ADMIN"),
            Rol(id_rol=33, id_clinica=1, nombre="MEDICO"),
        ])
        db.flush()
        for usuario, clinica, rol in ((1, 1, 31), (2, 2, 32), (3, 1, 33)):
            db.add(Usuario(id_usuario=usuario, id_clinica=clinica, id_rol=rol,
                           nombres="Usuario", apellidos=str(usuario), correo=f"u{usuario}@example.test",
                           password_hash="inutilizado", estado="ACTIVO"))
        db.flush()
        db.add(Medico(id_medico=1, id_usuario=3, id_clinica=1, matricula_profesional="PRUEBA1",
                      estado="activo"))
        db.flush()
        for clinica, inicio in ((1, time(9)), (2, time(9, 15))):
            db.add_all([
                VinculacionMedicoEntidad(id_medico=1, id_usuario=3, id_clinica=clinica,
                                         estado="ACTIVO"),
                Paciente(id_paciente=clinica, id_clinica=clinica, nombres="Paciente", apellidos=str(clinica),
                         ci=str(clinica), fecha_nacimiento=date(1990, 1, 1), genero="F", telefono="123456"),
                ServicioMedico(id_servicio=clinica, id_clinica=clinica, nombre="Consulta",
                               modalidad="TELECONSULTA", hora_inicio=inicio, hora_fin=time(12),
                               duracion_minutos=30, costo=0, estado="activo"),
            ])
            db.flush()
            db.add(HorarioMedico(id_medico=1, id_servicio=clinica, dia_semana=FECHA.isoweekday()))


def _reserva(engine, clinica, hora):
    with Session(engine) as db:
        usuario = db.get(Usuario, clinica)
        return service.crear_cita(
            db, CitaCreate(id_paciente=clinica, id_medico=1, fecha_cita=FECHA, hora_inicio=hora),
            tenant_id=clinica, current_user=usuario,
        )


def _resultado(operacion):
    try:
        operacion()
        return 200
    except HTTPException as exc:
        return exc.status_code


@pytest.mark.parametrize("clinica_hora", [(1, "09:00"), (2, "09:15")])
def test_reservas_simultaneas_compiten_por_el_mismo_medico(postgres, monkeypatch, clinica_hora):
    barrera = Barrier(2, timeout=5)
    original = service.bloquear_agenda_medico

    def bloquear_a_la_vez(db, id_medico):
        barrera.wait()
        original(db, id_medico)

    monkeypatch.setattr(service, "bloquear_agenda_medico", bloquear_a_la_vez)
    with ThreadPoolExecutor(max_workers=2) as pool:
        primera = pool.submit(_resultado, lambda: _reserva(postgres, 1, "09:00"))
        segunda = pool.submit(_resultado, lambda: _reserva(postgres, *clinica_hora))
        assert sorted([primera.result(timeout=10), segunda.result(timeout=10)]) == [200, 409]
    with Session(postgres) as db:
        assert db.scalar(select(func.count()).select_from(Cita)) == 1


def test_reprogramacion_en_conflicto_conserva_datos_y_cancelacion_libera(postgres):
    primera = _reserva(postgres, 1, "09:00")
    segunda = _reserva(postgres, 1, "09:30")
    assert segunda.hora_inicio == primera.hora_fin
    with Session(postgres) as db:
        usuario = db.get(Usuario, 1)
        with pytest.raises(HTTPException) as exc:
            service.actualizar_cita(db, segunda.id_cita, CitaUpdate(hora_inicio="09:00"),
                                     tenant_id=1, current_user=usuario)
        assert exc.value.status_code == 409
        db.rollback()
        assert db.get(Cita, segunda.id_cita).hora_inicio == "09:30"
        service.actualizar_cita(db, primera.id_cita, CitaUpdate(estado="CANCELADA"),
                                 tenant_id=1, current_user=usuario)
    assert _reserva(postgres, 1, "09:00").id_cita != primera.id_cita

def test_reserva_y_reprogramacion_simultaneas(postgres, monkeypatch):
    desplazable = _reserva(postgres, 2, "10:15")
    barrera = Barrier(2, timeout=5)
    original = service.bloquear_agenda_medico

    def bloquear_a_la_vez(db, id_medico):
        barrera.wait()
        original(db, id_medico)

    def reprogramar():
        with Session(postgres) as db:
            service.actualizar_cita(
                db, desplazable.id_cita, CitaUpdate(hora_inicio="09:15"),
                tenant_id=2, current_user=db.get(Usuario, 2),
            )

    monkeypatch.setattr(service, "bloquear_agenda_medico", bloquear_a_la_vez)
    with ThreadPoolExecutor(max_workers=2) as pool:
        alta = pool.submit(_resultado, lambda: _reserva(postgres, 1, "09:00"))
        cambio = pool.submit(_resultado, reprogramar)
        assert sorted([alta.result(timeout=10), cambio.result(timeout=10)]) == [200, 409]
    with Session(postgres) as db:
        assert db.get(Cita, desplazable.id_cita).hora_inicio == ("09:15" if cambio.result() == 200 else "10:15")
