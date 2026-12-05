import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.modules.medical_records.clinical_documents.storage import storage
from app.modules.medical_records.laboratory_results.dependencies import Contexto, PERMISO_REVIEW, tiene_permiso
from app.modules.medical_records.laboratory_results.models import ResultadoLaboratorio
from app.modules.medical_records.models import Paciente

from . import catalog, extraction
from .models import ExtractionJob, MeasurementVersion
from .schemas import Confirm, Correction, Draft, Identity, Job, Measurement, Row, Version

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Work:
    clinic: int
    result: int
    attempt: int
    key: str
    filename: str
    mime: str
    digest: str
    patient_name: str
    patient_id_number: str | None


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _result(db: Session, clinic: int, result_id: int, *, lock: bool = False) -> ResultadoLaboratorio:
    stmt = (
        select(ResultadoLaboratorio)
        .join(Paciente, Paciente.id_paciente == ResultadoLaboratorio.id_paciente)
        .where(ResultadoLaboratorio.id_resultado == result_id, ResultadoLaboratorio.id_clinica == clinic,
               Paciente.id_clinica == clinic)
    )
    result = db.scalar(stmt.with_for_update(of=ResultadoLaboratorio) if lock else stmt)
    if result is None:
        raise HTTPException(404, "Resultado no encontrado")
    if result.estado != "INCORPORADO":
        if lock:
            raise HTTPException(409, "El resultado debe estar incorporado")
        raise HTTPException(404, "Resultado no encontrado")
    return result


def _job(db: Session, clinic: int, result_id: int) -> ExtractionJob | None:
    return db.scalar(select(ExtractionJob).where(
        ExtractionJob.id_resultado == result_id, ExtractionJob.id_clinica == clinic,
    ))


def as_version(rec: MeasurementVersion) -> Version:
    return Version(
        medicion_id=rec.medicion_id, id_resultado=rec.id_resultado, version=rec.version,
        vigente=rec.vigente, autor=rec.autor, registrado_en=rec.registrado_en, motivo=rec.motivo,
        fila=Measurement.model_validate(rec.datos),
    )


def _view(db: Session, ctx: Contexto, job: ExtractionJob) -> Job:
    records = db.scalars(select(MeasurementVersion).where(
        MeasurementVersion.id_clinica == ctx.id_clinica,
        MeasurementVersion.id_resultado == job.id_resultado,
    ).order_by(MeasurementVersion.medicion_id, MeasurementVersion.version.desc()))
    stale = job.estado == "PROCESANDO" and job.plazo.replace(tzinfo=timezone.utc) <= _now()
    return Job(
        estado="FALLIDO" if stale else job.estado, error="TRABAJO_INTERRUMPIDO" if stale else job.error,
        revision=job.revision, intentos=job.intentos, identidad=job.identidad, filas=job.filas,
        mediciones=[as_version(record) for record in records],
        puede_revisar=tiene_permiso(db, ctx.id_rol, PERMISO_REVIEW),
    )


def read(db: Session, ctx: Contexto, result_id: int) -> Job | None:
    _result(db, ctx.id_clinica, result_id)
    job = _job(db, ctx.id_clinica, result_id)
    return _view(db, ctx, job) if job else None


def start(db: Session, ctx: Contexto, result_id: int, retry: bool) -> tuple[Job, Work | None]:
    result = _result(db, ctx.id_clinica, result_id, lock=True)
    job = _job(db, ctx.id_clinica, result_id)
    if job is not None:
        view = _view(db, ctx, job)
        if not retry or view.estado != "FALLIDO":
            return view, None
        if job.intentos >= 3:
            raise HTTPException(409, "El informe alcanzó el máximo de intentos de extracción")
        job.intentos += 1
        job.revision += 1
    else:
        job = ExtractionJob(id_resultado=result_id, id_clinica=ctx.id_clinica, intentos=1, revision=0)
        db.add(job)
    job.estado = "PROCESANDO"
    job.plazo = _now() + timedelta(seconds=90)
    job.identidad = "INDETERMINADA"
    job.filas = []
    job.error = None
    patient = db.execute(select(Paciente.nombres, Paciente.apellidos, Paciente.ci).where(
        Paciente.id_paciente == result.id_paciente, Paciente.id_clinica == ctx.id_clinica,
    )).one()
    task = Work(ctx.id_clinica, result_id, job.intentos, result.archivo_url, result.nombre_archivo,
                result.content_type, result.hash_archivo, f"{patient.nombres} {patient.apellidos}", patient.ci)
    view = _view(db, ctx, job)
    db.commit()
    return view, task


def process(task: Work) -> None:
    # La sesión de la petición ya cerró. No hay sesión abierta mientras lee o llama al proveedor.
    error = None
    identity = "INDETERMINADA"
    rows = []
    try:
        content = storage.read(task.key)
        if content is None:
            raise extraction.ExtractionError("ARCHIVO_NO_ENCONTRADO")
        pages = extraction.validate_file(content, task.filename, task.mime, task.digest)
        draft = extraction.extract(content, task.mime)
        identity = extraction.match_patient(draft, task.patient_name, task.patient_id_number)
        for raw in draft.filas:
            data = raw.model_dump()
            if raw.pagina is not None and raw.pagina > pages:
                data["pagina"] = None
            rows.append(_normalize(Row(
                **data, id=uuid4(), parametro=catalog.identify_parameter(raw.nombre_original),
            )).model_dump(mode="json"))
    except extraction.ExtractionError as exc:
        error = str(exc)
    except Exception as exc:
        logger.warning("No se pudo preparar el borrador (%s)", type(exc).__name__)
        error = "EXTRACCION_FALLIDA"
    with SessionLocal() as db, db.begin():
        try:
            result = _result(db, task.clinic, task.result, lock=True)
        except HTTPException:
            return
        job = _job(db, task.clinic, task.result)
        if job is None or job.estado != "PROCESANDO" or job.intentos != task.attempt:
            return
        if result.hash_archivo != task.digest:
            error = "ARCHIVO_INTEGRIDAD"
        job.revision += 1
        job.estado = "FALLIDO" if error else "BORRADOR"
        job.filas = [] if error else rows
        job.identidad = identity
        job.error = error


def _normalize(row: Row) -> Measurement:
    return Measurement(**row.model_dump(), unidad_normalizada=catalog.normalize_unit(row.parametro, row.unidad_original))


def _reviewable(db: Session, ctx: Contexto, result_id: int, revision: int) -> ExtractionJob:
    _result(db, ctx.id_clinica, result_id, lock=True)
    job = _job(db, ctx.id_clinica, result_id)
    if job is None or job.estado != "BORRADOR" or job.revision != revision:
        raise HTTPException(409, "El borrador cambió o aún no está disponible")
    return job


def save(db: Session, ctx: Contexto, result_id: int, data: Draft) -> Job:
    job = _reviewable(db, ctx, result_id, data.revision)
    ids = {row["id"] for row in job.filas}
    updated_ids = {str(row.id) for row in data.filas}
    if len(updated_ids) != len(data.filas) or not updated_ids <= ids:
        raise HTTPException(422, "Las filas deben pertenecer al borrador y ser únicas")
    job.filas = [_normalize(row).model_dump(mode="json") for row in data.filas]
    job.revision += 1
    view = _view(db, ctx, job)
    db.commit()
    return view


def verify_identity(db: Session, ctx: Contexto, result_id: int, data: Identity) -> Job:
    job = _reviewable(db, ctx, result_id, data.revision)
    job.identidad = "VERIFICADA"
    job.verificacion = {"autor": ctx.id_usuario, "fecha": _now().isoformat(), "motivo": data.motivo}
    job.revision += 1
    view = _view(db, ctx, job)
    db.commit()
    return view


def _validate_review(row: Measurement) -> None:
    lower, upper = row.intervalo_min, row.intervalo_max
    valid_number = row.tipo == "NUMERICO" and row.valor_numerico is not None and lower is None and upper is None
    valid_interval = (row.tipo == "INTERVALO" and lower is not None and upper is not None and lower <= upper
                      and row.valor_numerico is None and row.operador is None)
    valid_text = (row.tipo == "CUALITATIVO" and row.valor_numerico is None and row.operador is None
                  and lower is None and upper is None)
    if not row.revisada or not row.valor_original or not (valid_number or valid_interval or valid_text):
        raise HTTPException(422, "Cada fila retenida necesita un valor coherente y una revisión explícita")
    if row.fecha_examen and row.fecha_examen > _now().date():
        raise HTTPException(422, "La fecha del examen no puede ser futura")
    if row.referencia_min is not None and row.referencia_max is not None and row.referencia_min > row.referencia_max:
        raise HTTPException(422, "El límite inferior de referencia supera al superior")


def confirm(db: Session, ctx: Contexto, result_id: int, data: Confirm) -> Job:
    _result(db, ctx.id_clinica, result_id, lock=True)
    job = _job(db, ctx.id_clinica, result_id)
    if job and job.estado == "CONFIRMADO" and job.operacion == str(data.operacion):
        return _view(db, ctx, job)
    if job is None or job.estado != "BORRADOR" or job.revision != data.revision:
        raise HTTPException(409, "El borrador cambió o ya fue confirmado")
    if job.identidad not in {"COINCIDE", "VERIFICADA"}:
        raise HTTPException(409, "Verifica la identidad del paciente antes de confirmar")
    if not job.filas:
        raise HTTPException(422, "El borrador no tiene filas para confirmar")
    for payload in job.filas:
        row = Measurement.model_validate(payload)
        _validate_review(row)
        db.add(MeasurementVersion(
            medicion_id=str(row.id), version=1, id_resultado=result_id, id_clinica=ctx.id_clinica,
            vigente=True, datos=payload, operacion=str(data.operacion), autor=ctx.id_usuario, registrado_en=_now(),
        ))
    job.estado = "CONFIRMADO"
    job.operacion = str(data.operacion)
    job.revision += 1
    db.flush()
    view = _view(db, ctx, job)
    db.commit()
    return view


def rectify(db: Session, ctx: Contexto, result_id: int, measurement_id: UUID, data: Correction) -> Job:
    _result(db, ctx.id_clinica, result_id, lock=True)
    job = _job(db, ctx.id_clinica, result_id)
    if job is None or job.estado != "CONFIRMADO":
        raise HTTPException(409, "El resultado aún no tiene mediciones confirmadas")
    if data.fila.id != measurement_id:
        raise HTTPException(422, "La fila no corresponde a la medición")
    versions = select(MeasurementVersion).where(
        MeasurementVersion.medicion_id == str(measurement_id),
        MeasurementVersion.id_resultado == result_id, MeasurementVersion.id_clinica == ctx.id_clinica,
    )
    new = _normalize(data.fila)
    payload = new.model_dump(mode="json")
    previous = db.scalar(versions.where(MeasurementVersion.operacion == str(data.operacion)))
    if previous:
        if previous.version != data.version + 1 or previous.datos != payload or previous.motivo != data.motivo:
            raise HTTPException(409, "El identificador de la rectificación ya se usó con otros datos")
        return _view(db, ctx, job)
    current = db.scalar(versions.where(MeasurementVersion.vigente.is_(True)))
    if current is None:
        raise HTTPException(404, "Medición no encontrada")
    if current.version != data.version:
        raise HTTPException(409, "La medición cambió. Recarga su versión vigente")
    _validate_review(new)
    current.vigente = False
    db.flush()
    db.add(MeasurementVersion(
        medicion_id=str(measurement_id), version=current.version + 1, id_resultado=result_id,
        id_clinica=ctx.id_clinica, vigente=True, datos=payload, operacion=str(data.operacion),
        autor=ctx.id_usuario, registrado_en=_now(), motivo=data.motivo,
    ))
    job.revision += 1
    db.flush()
    view = _view(db, ctx, job)
    db.commit()
    return view
