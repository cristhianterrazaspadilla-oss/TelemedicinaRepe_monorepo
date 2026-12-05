from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.conversational_ai import normalized
from app.core.database import get_db
from app.core.security import decode_access_token
from app.core.tenant_status import CANONICAL_ACTIVE, canonical_tenant_status
from app.modules.auth.dependencies import get_current_user, security
from app.modules.auth.models import Clinica, SesionActiva, Usuario
from app.modules.medical_records.models import Paciente


@dataclass(frozen=True)
class BookingActor:
    user: Usuario
    clinic_id: int
    patient_id: int
    jti: str


def booking_actor(
    user: Usuario = Depends(get_current_user),
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
    tenant_header: str | None = Header(None, alias="X-Tenant-ID"),
    db: Session = Depends(get_db),
) -> BookingActor:
    clinic_id = user.id_clinica
    if normalized(user.rol or "").strip() != "paciente" or not clinic_id:
        raise HTTPException(403, "Se requiere un paciente con clínica")
    if tenant_header and tenant_header != str(clinic_id):
        raise HTTPException(403, "Clínica fuera de tu sesión")
    clinic = db.get(Clinica, clinic_id)
    if clinic is None or canonical_tenant_status(clinic.estado) != CANONICAL_ACTIVE:
        raise HTTPException(403, "Se requiere una clínica activa")
    if credentials is None:
        raise HTTPException(401, "Se requiere una sesión")
    jti = decode_access_token(credentials.credentials).get("jti")
    if not isinstance(jti, str) or not db.scalar(select(SesionActiva.jti).where(
        SesionActiva.jti == jti, SesionActiva.id_usuario == user.id_usuario,
        SesionActiva.id_clinica == clinic_id, SesionActiva.revocada_en.is_(None),
    )):
        raise HTTPException(401, "Inicia sesión para reservar")
    patients = db.scalars(select(Paciente.id_paciente).where(
        Paciente.id_usuario == user.id_usuario, Paciente.id_clinica == clinic_id,
    ).limit(2)).all()
    if len(patients) != 1:
        raise HTTPException(403, "Se requiere una única ficha propia en esta clínica")
    return BookingActor(user, clinic_id, patients[0], jti)
