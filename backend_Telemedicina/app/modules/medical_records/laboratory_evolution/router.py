from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.medical_records.laboratory_measurements.dependencies import clinician
from app.modules.medical_records.laboratory_measurements.schemas import Parameter
from app.modules.medical_records.laboratory_results.dependencies import Contexto

from . import service
from .schemas import Evolution

router = APIRouter(prefix="/api/v1/pacientes", tags=["Evolución de laboratorio (CU40)"])


@router.get("/{id_paciente}/evolucion-laboratorio", response_model=Evolution)
def laboratory_evolution(id_paciente: int, parametro: Parameter | None = None, desde: date | None = None,
                         hasta: date | None = None, ctx: Contexto = Depends(clinician), db: Session = Depends(get_db)):
    return service.read(db, ctx.id_clinica, id_paciente, parametro, desde, hasta)
