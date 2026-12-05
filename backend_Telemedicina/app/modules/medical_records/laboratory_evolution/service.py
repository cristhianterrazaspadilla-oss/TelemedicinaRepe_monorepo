from datetime import date

from fastapi import HTTPException
from sqlalchemy import Date, cast, func, select
from sqlalchemy.orm import Session

from app.core.conversational_ai import normalized
from app.modules.medical_records.laboratory_measurements.catalog import PARAMETERS
from app.modules.medical_records.laboratory_measurements.models import MeasurementVersion
from app.modules.medical_records.laboratory_measurements.schemas import Parameter
from app.modules.medical_records.laboratory_measurements.service import as_version
from app.modules.medical_records.laboratory_results.models import ResultadoLaboratorio
from app.modules.medical_records.models import Paciente

from .schemas import Entry, Evolution, Point, Series


def group_series(entries: list[Entry]) -> list[Series]:
    groups: dict[tuple, Series] = {}
    for entry in entries:
        row = entry.fila
        if (row.tipo != "NUMERICO" or row.operador or row.valor_numerico is None
                or not row.parametro or not row.unidad_normalizada):
            continue
        complete = bool(row.muestra and row.metodo)
        context = (normalized(row.muestra or ""), normalized(row.metodo or ""))
        isolated = None if complete else entry.medicion_id
        key = (row.parametro, row.unidad_normalizada, *context, isolated)
        if key not in groups:
            groups[key] = Series(parametro=row.parametro, unidad=row.unidad_normalizada, muestra=row.muestra,
                                 metodo=row.metodo, comparable=complete, puntos=[])
        groups[key].puntos.append(Point(medicion_id=entry.medicion_id, fecha=entry.fecha, valor=row.valor_numerico))
    for series in groups.values():
        if series.comparable and len(series.puntos) >= 2:
            series.diferencia = series.puntos[-1].valor - series.puntos[-2].valor
    return list(groups.values())


def read(db: Session, clinic: int, patient: int, parameter: Parameter | None,
         since: date | None, until: date | None) -> Evolution:
    if since and until and since > until:
        raise HTTPException(422, "La fecha inicial debe preceder a la fecha final")
    if not db.scalar(select(Paciente.id_paciente).where(
        Paciente.id_paciente == patient, Paciente.id_clinica == clinic,
    )):
        raise HTTPException(404, "Paciente no encontrado")
    rec, result = MeasurementVersion, ResultadoLaboratorio
    exam_date = func.coalesce(cast(rec.datos["fecha_examen"].as_string(), Date), result.fecha_realizacion)
    query = select(rec, result.fecha_realizacion).join(result, result.id_resultado == rec.id_resultado).where(
        rec.id_clinica == clinic, rec.vigente.is_(True), result.id_clinica == clinic,
        result.id_paciente == patient, result.estado == "INCORPORADO",
    )
    if parameter:
        query = query.where(rec.datos["parametro"].as_string() == parameter)
    if since:
        query = query.where(exam_date >= since)
    if until:
        query = query.where(exam_date <= until)
    records = db.execute(query.order_by(exam_date.desc(), rec.registrado_en.desc(), rec.medicion_id).limit(501)).all()
    entries = []
    for measurement, fallback in reversed(records[:500]):
        version = as_version(measurement)
        entries.append(Entry(**version.model_dump(), fecha=version.fila.fecha_examen or fallback,
                             fecha_de_resultado=version.fila.fecha_examen is None))
    series = group_series(entries)
    notices = []
    if len(records) > 500:
        notices.append("Se muestran las 500 mediciones más recientes. Acota el período para revisar las anteriores.")
    if not any(len(item.puntos) > 1 and item.comparable for item in series):
        notices.append("No hay suficientes puntos comparables para calcular una diferencia.")
    if len(series) > 1:
        notices.append("Cada serie separa parámetros, unidades o contextos distintos o incompletos.")
    if sum(len(item.puntos) for item in series) < len(entries):
        notices.append("Los cualitativos, intervalos, valores con operador y unidades desconocidas figuran en la tabla.")
    return Evolution(parametros={code: item[0] for code, item in PARAMETERS.items()},
                     mediciones=entries, series=series, avisos=notices)
