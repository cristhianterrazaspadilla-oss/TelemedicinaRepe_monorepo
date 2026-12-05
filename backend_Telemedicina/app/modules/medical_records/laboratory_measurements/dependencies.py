from fastapi import Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.tenant_status import CANONICAL_ACTIVE, canonical_tenant_status
from app.modules.appointments.models import Medico
from app.modules.auth.models import Clinica
from app.modules.medical_records.laboratory_results.dependencies import (
    Contexto, PERMISO_DESCARGA, PERMISO_READ, PERMISO_REVIEW, requerir_permisos, tiene_permiso,
)


def is_active_doctor(db: Session, user_id: int, clinic_id: int) -> bool:
    return db.scalar(select(Medico.id_medico).where(
        Medico.id_usuario == user_id, Medico.id_clinica == clinic_id,
        func.lower(Medico.estado) == "activo",
    ).limit(1)) is not None


def clinician(
    ctx: Contexto = Depends(requerir_permisos(PERMISO_READ, PERMISO_DESCARGA)),
    db: Session = Depends(get_db),
) -> Contexto:
    if ctx.rol != "MEDICO":
        raise HTTPException(403, "Se requiere un médico autorizado")
    active_clinic = db.scalar(select(Clinica.estado).where(Clinica.id_clinica == ctx.id_clinica))
    if canonical_tenant_status(active_clinic) != CANONICAL_ACTIVE or not is_active_doctor(
        db, ctx.id_usuario, ctx.id_clinica
    ):
        raise HTTPException(403, "Se requiere un médico activo en la clínica de la sesión")
    return ctx


def reviewer(ctx: Contexto = Depends(clinician), db: Session = Depends(get_db)) -> Contexto:
    if not tiene_permiso(db, ctx.id_rol, PERMISO_REVIEW):
        raise HTTPException(403, "Se requiere permiso de revisión de resultados")
    return ctx
