from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.medical_records.laboratory_results.dependencies import Contexto

from . import service
from .dependencies import clinician, reviewer
from .schemas import Confirm, Correction, Draft, Identity, Job, Start

router = APIRouter(
    prefix="/api/v1/resultados-laboratorio/{id_resultado}/mediciones", tags=["Mediciones de laboratorio (CU39)"],
)


@router.get("", response_model=Job | None)
def read(id_resultado: int, ctx: Contexto = Depends(clinician), db: Session = Depends(get_db)):
    return service.read(db, ctx, id_resultado)


@router.post("/extraer", response_model=Job)
def start_extraction(id_resultado: int, body: Start, background: BackgroundTasks, response: Response,
                     ctx: Contexto = Depends(reviewer), db: Session = Depends(get_db)):
    view, work = service.start(db, ctx, id_resultado, body.reintentar)
    if work:
        background.add_task(service.process, work)
    if view.estado == "PROCESANDO":
        response.status_code = 202
    return view


@router.put("/borrador", response_model=Job)
def save_draft(id_resultado: int, body: Draft, ctx: Contexto = Depends(reviewer), db: Session = Depends(get_db)):
    return service.save(db, ctx, id_resultado, body)


@router.post("/identidad", response_model=Job)
def verify_identity(id_resultado: int, body: Identity, ctx: Contexto = Depends(reviewer), db: Session = Depends(get_db)):
    return service.verify_identity(db, ctx, id_resultado, body)


@router.post("/confirmar", response_model=Job)
def confirm(id_resultado: int, body: Confirm, ctx: Contexto = Depends(reviewer), db: Session = Depends(get_db)):
    return service.confirm(db, ctx, id_resultado, body)


@router.post("/{medicion_id}/rectificar", response_model=Job)
def rectify(id_resultado: int, medicion_id: UUID, body: Correction,
            ctx: Contexto = Depends(reviewer), db: Session = Depends(get_db)):
    return service.rectify(db, ctx, id_resultado, medicion_id, body)
