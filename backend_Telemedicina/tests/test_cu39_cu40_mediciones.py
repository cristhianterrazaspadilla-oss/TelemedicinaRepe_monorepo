import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from hashlib import sha256
from io import BytesIO
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import hash_password
from app.main import app
from app.modules.appointments.models import Medico
from app.modules.medical_records.laboratory_measurements import extraction, service
from app.modules.medical_records.laboratory_measurements.schemas import Extraction, RawRow
from scripts.cu39_cu40_demo_reports import IDENTITY, PATIENT, report_pdf
from cu11_support import seed_clinicas_roles_permisos, seed_dominio_basico, usar_storage_temporal


@pytest.fixture
def migrated_db(monkeypatch, tmp_path):
    url = os.environ.get("TEST_CU25_POSTGRES_URL")
    if not url:
        pytest.skip("Se requiere TEST_CU25_POSTGRES_URL")
    parsed = make_url(url)
    assert parsed.get_backend_name() == "postgresql" and parsed.host in {"localhost", "127.0.0.1", "::1"}
    dbname = "cu39_" + uuid4().hex
    admin = create_engine(parsed, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f"CREATE DATABASE {dbname}"))
    engine = create_engine(parsed.set(database=dbname))

    def local_db():
        with Session(engine, autoflush=False) as db:
            yield db

    try:
        config = Config("alembic.ini")
        with engine.connect() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
        usar_storage_temporal(monkeypatch, tmp_path)
        monkeypatch.setattr(service, "SessionLocal", lambda: Session(engine, autoflush=False))
        with Session(engine) as db:
            ids = seed_clinicas_roles_permisos(db)
            domain = seed_dominio_basico(db, ids)
            patient = domain["pac1"]
            patient.nombres, patient.apellidos, patient.ci = "Lucia", "Laboratorio Demo", IDENTITY
            for role in ("medico", "admin"):
                domain[role].password_hash = hash_password("cu39-test-password")
                domain[role].correo = f"{role}1@telemedicina.com"
            doctor = domain["medico"]
            db.add(Medico(id_usuario=doctor.id_usuario, id_clinica=1, matricula_profesional="CU39-DEMO"))
            patient_id = patient.id_paciente
            foreign_patient_id = domain["pac2"].id_paciente
            db.commit()
        app.dependency_overrides[get_db] = local_db
        yield TestClient(app), patient_id, foreign_patient_id
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()
        with admin.connect() as connection:
            connection.execute(text(f"DROP DATABASE {dbname}"))
        admin.dispose()


def auth(client, role):
    response = client.post("/auth/login", json={
        "correo": f"{role}1@telemedicina.com", "password": "cu39-test-password",
    })
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def upload(client, headers, patient, day, glucose):
    response = client.post("/api/v1/resultados-laboratorio", headers=headers,
                           data={"id_paciente": patient, "codigo_examen": "HEMOGRAMA",
                                 "fecha_realizacion": day.isoformat(), "laboratorio_origen": "CU39 ficticio"},
                           files={"archivo": ("demo.pdf", report_pdf(day, glucose), "application/pdf")})
    assert response.status_code == 201, response.text
    return f"/api/v1/resultados-laboratorio/{response.json()['id_resultado']}"


def test_review_evolution_rectification_and_annulment(migrated_db, monkeypatch):
    client, patient, foreign_patient = migrated_db
    doctor, admin = auth(client, "medico"), auth(client, "admin")
    response = client.get(f"/api/v1/pacientes/{foreign_patient}/evolucion-laboratorio", headers=doctor)
    assert response.status_code == 404
    evolution = f"/api/v1/pacientes/{patient}/evolucion-laboratorio"
    assert client.get(evolution, headers=admin).status_code == 403
    reports = []
    for day, glucose in ((date(2026, 10, 12), 87), (date(2026, 11, 16), 93)):
        source = upload(client, doctor, patient, day, glucose)
        reports.append(source)
        url = source + "/mediciones"
        draft = Extraction(
            legible=True, nombre_paciente="Otra Persona", documento_paciente="999999",
            filas=[
                RawRow(nombre_original="Glucosa", tipo="NUMERICO", valor_original=str(glucose),
                       valor_numerico=glucose, unidad_original="mg/dL", muestra="suero", metodo="enzimático", pagina=1),
                RawRow(nombre_original="Creatinina", tipo="NUMERICO", valor_original="<5",
                       valor_numerico=5, operador="<", unidad_original="mg/dL"),
                RawRow(nombre_original="Nitritos", tipo="CUALITATIVO", valor_original="Negativo"),
                RawRow(nombre_original="Hemoglobina", tipo="NUMERICO", valor_original="13",
                       valor_numerico=13, unidad_original="unidad X"),
            ],
        )
        monkeypatch.setattr(extraction, "extract", lambda *_: draft)
        started = client.post(url + "/extraer", headers=doctor, json={})
        assert started.status_code == 202 and started.json()["estado"] == "PROCESANDO", started.text
        state = client.get(url, headers=doctor).json()
        assert state["estado"] == "BORRADOR" and state["identidad"] == "DISCREPA", state
        assert client.post(url + "/extraer", headers=doctor, json={"reintentar": True}).json() == state
        assert all(row["id_resultado"] != int(source.split("/")[-1])
                   for row in client.get(evolution, headers=doctor).json()["mediciones"])
        rows = [{key: value for key, value in row.items() if key != "unidad_normalizada"} | {"revisada": True}
                for row in state["filas"]]
        saved = client.put(url + "/borrador", headers=doctor, json={"revision": state["revision"], "filas": rows})
        assert saved.status_code == 200, saved.text
        payload = {"revision": saved.json()["revision"], "operacion": str(uuid4())}
        assert client.post(url + "/confirmar", headers=doctor, json=payload).status_code == 409
        verified = client.post(url + "/identidad", headers=doctor, json={
            "revision": payload["revision"], "motivo": "Identidad comparada con el informe ficticio original",
        })
        assert verified.status_code == 200, verified.text
        payload["revision"] = verified.json()["revision"]
        with ThreadPoolExecutor(max_workers=2) as workers:
            first, retry = workers.map(lambda _: client.post(url + "/confirmar", headers=doctor, json=payload), range(2))
        assert first.status_code == retry.status_code == 200, (first.text, retry.text)
        assert first.json() == retry.json() and len(first.json()["mediciones"]) == 4
        assert client.post(url + "/confirmar", headers=doctor, json=payload | {"operacion": str(uuid4())}).status_code == 409

    all_result = client.get(evolution, headers=doctor)
    assert all_result.status_code == 200, all_result.text
    assert len(all_result.json()["mediciones"]) == 8 and len(all_result.json()["series"]) == 1
    assert all_result.json()["series"][0]["diferencia"] == "6"
    rows_by_parameter = {entry["fila"]["parametro"]: entry["fila"] for entry in all_result.json()["mediciones"]}
    assert rows_by_parameter["CREATININA"]["operador"] == "<"
    assert rows_by_parameter["NITRITOS"]["valor_original"] == "Negativo"
    assert rows_by_parameter["HEMOGLOBINA"]["unidad_original"] == "unidad X"
    assert rows_by_parameter["HEMOGLOBINA"]["unidad_normalizada"] is None
    filtered = client.get(evolution, headers=doctor, params={"parametro": "GLUCOSA"}).json()
    original = filtered["mediciones"][-1]
    row = {key: value for key, value in original["fila"].items() if key != "unidad_normalizada"}
    row.update(valor_original="5.2", valor_numerico="5.2", unidad_original="mmol/L")
    correction = {"version": 1, "operacion": str(uuid4()), "motivo": "Relectura del dato impreso original", "fila": row}
    rectification_url = reports[-1] + f"/mediciones/{row['id']}/rectificar"
    changed = client.post(rectification_url, headers=doctor, json=correction)
    assert changed.status_code == 200, changed.text
    assert changed.json() == client.post(rectification_url, headers=doctor, json=correction).json()
    assert {v["version"]: v["vigente"] for v in changed.json()["mediciones"] if v["medicion_id"] == row["id"]} == {1: False, 2: True}
    separated = client.get(evolution, headers=doctor, params={"parametro": "GLUCOSA"}).json()
    assert {item["unidad"]: len(item["puntos"]) for item in separated["series"]} == {"mg/dL": 1, "mmol/L": 1}
    assert all(item["diferencia"] is None for item in separated["series"])
    assert client.get(evolution, headers=doctor, params={"parametro": "GLUCOSA", "desde": "2026-11-01"}).json()["mediciones"][0]["version"] == 2
    assert client.get(reports[-1] + "/archivo", headers=doctor).content == report_pdf(date(2026, 11, 16), 93)
    response = client.post(reports[-1] + "/anular", headers=doctor, json={"motivo": "Anulación de informe ficticio"})
    assert response.status_code == 200, response.text
    assert len(client.get(evolution, headers=doctor).json()["mediciones"]) == 4


def test_protected_pdf():
    output = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(100, 100)
    writer.encrypt("password")
    writer.write(output)
    blob = output.getvalue()
    with pytest.raises(extraction.ExtractionError, match="PDF_PROTEGIDO"):
        extraction.validate_file(blob, "demo.pdf", "application/pdf", sha256(blob).hexdigest())
