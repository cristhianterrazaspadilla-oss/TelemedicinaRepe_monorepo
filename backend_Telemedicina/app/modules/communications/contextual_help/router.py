from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.core.conversational_ai import normalized
from app.core.database import get_db
from app.core.multitenancy import is_super_admin
from app.core.tenant_status import CANONICAL_ACTIVE, canonical_tenant_status
from app.modules.appointments.doctor_entity_links.context import resolve_active_medical_link_for_tenant
from app.modules.auth.dependencies import get_current_tenant_id_opcional, get_current_user
from app.modules.auth.models import Clinica, Usuario
from app.modules.medical_records.laboratory_measurements.dependencies import is_active_doctor
from .catalog import LAB_READ, LAB_REVIEW
from .schemas import HelpRequest, HelpResponse
from .service import answer

router = APIRouter(prefix="/api/v1/asistente", tags=["CU37 Ayuda contextual"])


@router.post("/ayuda", response_model=HelpResponse)
def help_message(
    request: HelpRequest,
    user: Usuario = Depends(get_current_user),
    tenant_id: int | None = Depends(get_current_tenant_id_opcional),
    tenant_header: str | None = Header(None, alias="X-Tenant-ID"),
    db: Session = Depends(get_db),
):
    if is_super_admin(user):
        return answer(request, "global", set())
    if tenant_header and tenant_header != str(tenant_id):
        raise HTTPException(403, "Clínica fuera del contexto autenticado")
    context = resolve_active_medical_link_for_tenant(db, user, tenant_id) if tenant_id else None
    if context is None and tenant_id != user.id_clinica:
        raise HTTPException(403, "Clínica fuera del contexto autenticado")
    role_name = normalized((context.rol_principal if context else user.rol) or "").strip()
    roles = {"admin": "admin", "administrador": "admin", "administracion": "admin",
             "medico": "medico", "doctor": "medico", "medico_especialista": "medico",
             "recepcion": "recepcion", "paciente": "paciente"}
    role = roles.get(role_name)
    clinic = db.get(Clinica, tenant_id) if tenant_id else None
    if not role:
        raise HTTPException(403, "Rol fuera del contexto de ayuda")
    if not clinic or canonical_tenant_status(clinic.estado) != CANONICAL_ACTIVE:
        if request.pantalla != "inicio":
            raise HTTPException(403, "Clínica fuera del contexto de ayuda")
        return HelpResponse(mensaje="Selecciona una clínica activa para consultar sus guías.",
                            guias=[], fuente="estatica")
    permissions = set(context.permisos) if context else {
        code
        for p in (user.rol_rel.permisos if user.rol_rel else ())
        if p.estado.upper() == "ACTIVO"
        for code in (p.nombre, f"{p.modulo}:{p.accion}".lower())
        if code
    }
    if tenant_id != user.id_clinica:
        permissions.difference_update(LAB_REVIEW)
    can_use_laboratory = role == "medico" and LAB_READ <= permissions and is_active_doctor(
        db, user.id_usuario, tenant_id
    )
    db.rollback()
    return answer(request, role, permissions, active_doctor=can_use_laboratory)
