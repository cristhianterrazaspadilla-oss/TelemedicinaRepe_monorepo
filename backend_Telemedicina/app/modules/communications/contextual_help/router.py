from fastapi import APIRouter, Depends, File, Header, HTTPException, Request, UploadFile
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.core.audio_transcription import (TranscriptionResponse, get_transcription_provider, transcribe_upload)
from app.core.conversational_ai import normalized
from app.core.database import get_db
from app.core.multitenancy import is_super_admin
from app.core.security import decode_access_token
from app.core.tenant_status import CANONICAL_ACTIVE, canonical_tenant_status
from app.modules.appointments.conversational_booking.dependencies import booking_actor
from app.modules.appointments.doctor_entity_links.context import resolve_active_medical_link_for_tenant
from app.modules.auth.dependencies import get_current_tenant_id_opcional, get_current_user, security
from app.modules.auth.models import Clinica, Usuario
from app.modules.medical_records.laboratory_measurements.dependencies import is_active_doctor
from .catalog import LAB_READ, LAB_REVIEW
from .context import read_context, sign_topics
from .queries import QueryActor
from .schemas import HelpRequest, HelpResponse
from .service import answer

router = APIRouter(prefix="/api/v1/asistente", tags=["CU37 Ayuda contextual"])


@router.post("/transcribir", response_model=TranscriptionResponse, dependencies=[Depends(get_current_user)])
async def transcribir_asistente(
    request: Request,
    audio: UploadFile = File(...),
    provider=Depends(get_transcription_provider),
):
    return await transcribe_upload(request, audio, provider)


@router.post("/ayuda", response_model=HelpResponse)
def help_message(
    request: HelpRequest,
    user: Usuario = Depends(get_current_user),
    tenant_id: int | None = Depends(get_current_tenant_id_opcional),
    tenant_header: str | None = Header(None, alias="X-Tenant-ID"),
    db: Session = Depends(get_db),
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
):
    jti = decode_access_token(credentials.credentials).get("jti") if credentials else None
    if is_super_admin(user):
        return _reply(request, "global", set(), (user.id_usuario, jti, None, "global"))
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
        return HelpResponse(mensaje="Selecciona una clínica activa para consultar sus guías.", intencion="aclarar")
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
    can_book = False
    if role == "paciente" and credentials is not None:
        try:
            booking_actor(user, credentials, tenant_header, db)
        except HTTPException as exc:
            if exc.status_code not in (401, 403):
                raise
        else:
            can_book = True
    scope = (user.id_usuario, jti, tenant_id, role)
    actor = QueryActor(db, user, tenant_id, role, permissions,
                       appointments=role != "medico" or context is None or context.link.id_medico is not None,
                       home_clinic=tenant_id == user.id_clinica)
    db.rollback()
    return _reply(request, role, permissions, scope, active_doctor=can_use_laboratory, can_book=can_book,
                  query_actor=actor)


def _reply(request, role, permissions, scope, *, active_doctor=False, can_book=False, query_actor=None):
    previous, prior_query = read_context(request.contexto, scope) if scope[1] else ((), None)
    if prior_query and (not query_actor or prior_query.operacion not in query_actor.allowed()):
        prior_query = None
    result = answer(request, role, permissions, active_doctor=active_doctor, can_book=can_book,
                    previous_topics=previous, previous_query=prior_query, query_actor=query_actor)
    if scope[1] and result._query:
        topic = query_actor.allowed()[result._query.operacion]
        result.contexto = sign_topics((topic,), scope, result._query)
    elif scope[1] and result.intencion in {"orientar", "abrir", "aclarar"} and result.guias:
        result.contexto = sign_topics(tuple(guide.id for guide in result.guias), scope)
    elif scope[1] and result.intencion in {"bienvenida", "saludar", "descubrir"} and previous:
        result.contexto = request.contexto
    return result
