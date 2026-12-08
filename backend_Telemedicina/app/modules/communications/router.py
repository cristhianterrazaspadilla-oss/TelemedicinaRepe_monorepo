from fastapi import APIRouter, Depends, status, Query, Request, Response, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional
from app.core.database import get_db
from app.modules.auth.dependencies import get_current_user, get_required_tenant_id, get_current_tenant_id
from app.modules.auth.models import Usuario
from app.modules.appointments.models import Cita
from app.modules.communications import service, teleconsulta_access
from app.modules.communications.schemas import (
    AccesoTeleconsultaDTO,
    TeleconsultaViewDTO,
    ChatMessageDTO,
    SendChatMessageCommand,
    PresenciaTeleconsultaDTO,
    ActualizarPresenciaCommand,
    MensajeRealtimeDTO,
    WebrtcSignalCommand,
    WebrtcSignalDTO,
    EmitirRecetaTeleconsultaCommand,
)

router = APIRouter(prefix="/citas", tags=["Teleconsulta y Chat (CU15)"])


def require_clinical_appointment_access(
    id_cita: int, db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user), tenant: int = Depends(get_required_tenant_id),
) -> tuple[Cita, str, Usuario]:
    cita, role = teleconsulta_access.buscar_participante(db, user, tenant, id_cita)
    return cita, "DOCTOR" if role == "MEDICO" else role, user


def require_virtual_appointment(context=Depends(require_clinical_appointment_access)):
    if not teleconsulta_access.es_virtual(context[0]) or not context[0].medico or context[0].medico.id_clinica != context[0].id_clinica:
        raise HTTPException(404, "Videoconsulta no encontrada")
    return context


@router.get("/{id_cita}/teleconsulta/acceso", response_model=AccesoTeleconsultaDTO)
def acceso_teleconsulta(
    id_cita: int, db: Session = Depends(get_db), user: Usuario = Depends(get_current_user),
    tenant: int = Depends(get_required_tenant_id),
):
    return teleconsulta_access.acceso_por_cita(db, user, tenant, id_cita)


@router.get(
    "/me/teleconsulta",
    response_model=TeleconsultaViewDTO,
    summary="Obtener teleconsulta activa o más reciente del usuario autenticado (CU15)",
)
def obtener_mi_teleconsulta_activa(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
    tenant_id: int = Depends(get_required_tenant_id),
):
    """Localiza la cita médica activa más reciente del paciente o médico para inicializar teleconsulta."""
    # Buscar si el usuario es paciente con una cita
    cita = (
        db.query(Cita)
        .join(Cita.paciente)
        .filter(Cita.paciente.has(id_usuario=current_user.id_usuario))
        .filter((Cita.id_clinica == tenant_id) | (Cita.id_clinica.is_(None)))
        .order_by(Cita.id_cita.desc())
        .first()
    )

    # Si no es paciente, buscar si es médico con una cita
    if not cita:
        cita = (
            db.query(Cita)
            .join(Cita.medico)
            .filter(Cita.medico.has(id_usuario=current_user.id_usuario))
            .filter((Cita.id_clinica == tenant_id) | (Cita.id_clinica.is_(None)))
            .order_by(Cita.id_cita.desc())
            .first()
        )

    # Si no tiene citas registradas, solo administradores pueden previsualizar la última cita de la clínica
    es_admin = current_user.id_rol == 1
    if not cita and es_admin:
        cita = (
            db.query(Cita)
            .filter((Cita.id_clinica == tenant_id) | (Cita.id_clinica.is_(None)))
            .order_by(Cita.id_cita.desc())
            .first()
        )

    if cita:
        return service.obtener_teleconsulta(db, cita.id_cita, current_user, tenant_id)

    # Si no existe ninguna cita aún en la BD, generar la vista inicial basada en el perfil del usuario
    nombre_completo = f"{current_user.nombres} {current_user.apellidos or ''}".strip()
    ini1 = current_user.nombres[:1].upper() if current_user.nombres else "C"
    ini2 = current_user.apellidos[:1].upper() if current_user.apellidos else "P"

    from app.modules.communications.schemas import (
        UsuarioActivoDTO,
        PatientSummaryDTO,
        AppointmentDetailsDTO,
        DoctorProfileSummaryDTO,
    )

    return TeleconsultaViewDTO(
        nombreClinica="Hospital San Juan de Dios",
        usuarioActivo=UsuarioActivoDTO(
            idUsuario=current_user.id_usuario,
            nombre=nombre_completo,
            iniciales=f"{ini1}{ini2}",
        ),
        paciente=PatientSummaryDTO(
            idPaciente=current_user.id_usuario,
            nombreCompleto=nombre_completo,
            identificacionId="12345678X",
            inicialesAvatar=f"{ini1}{ini2}",
            seguroProveedor="Sanitas Plus",
            seguroPoliza="Sanitas Plus",
        ),
        cita=AppointmentDetailsDTO(
            idCita=105,
            nombreMedico="Dra. Ana López",
            especialidad="Medicina General",
            rangoFechas="02/09/2024 - 01/02/2024",
            horaTeleconsulta="17:00 h",
            modalidad="TELEMEDICINA",
            estado="CONFIRMADA",
        ),
        medico=DoctorProfileSummaryDTO(
            idMedico=42,
            nombreCompleto="Dra. Ana López",
            cargoEtiqueta="Su Médico",
            biografia="Dra. Ana López es especialista en medicina general, con trayectoria en atención ambulatoria, medicina preventiva y seguimiento clínico personalizado.",
            fotoUrl="https://images.unsplash.com/photo-1559839734-2b71ea197ec2?auto=format&fit=crop&q=80&w=400",
            estadoDisponibilidad="DISPONIBLE",
        ),
        mensajes=[
            ChatMessageDTO(
                idMensaje=1,
                idRemitente=42,
                nombreRemitente="Dra. López",
                rolRemitente="MEDICO",
                contenido=f"Hola {nombre_completo}, estoy revisando su historial. ¿Tiene alguna pregunta antes de empezar?",
                horaDisplay="17:00 h",
                avatarUrl="https://images.unsplash.com/photo-1559839734-2b71ea197ec2?auto=format&fit=crop&q=80&w=120",
                esPropio=False,
                leido=True,
            )
        ],
    )


@router.get(
    "/{id_cita}/teleconsulta",
    response_model=TeleconsultaViewDTO,
    summary="Obtener vista y estado consolidado de teleconsulta (CU15)",
)
def obtener_teleconsulta(
    id_cita: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
    tenant_id: int = Depends(get_required_tenant_id),
):
    """Retorna los datos de filiación, cita médica, ficha del médico tratante e historial de chat."""
    return service.obtener_teleconsulta(db, id_cita, current_user, tenant_id)


@router.post(
    "/{id_cita}/chat/mensajes",
    response_model=ChatMessageDTO,
    status_code=status.HTTP_201_CREATED,
    summary="Enviar mensaje al chat de la cita médica (CU15)",
)
def enviar_mensaje_chat(
    id_cita: int,
    command: SendChatMessageCommand,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
    tenant_id: int = Depends(get_required_tenant_id),
):
    """Registra y persiste un mensaje en el chat de la teleconsulta con actualización en base de datos."""
    return service.enviar_mensaje_chat(db, id_cita, command, current_user, tenant_id)


@router.get("/{id_cita}/presencia", response_model=PresenciaTeleconsultaDTO)
def obtener_presencia_teleconsulta(
    db: Session = Depends(get_db), context=Depends(require_virtual_appointment),
):
    return service.obtener_presencia_teleconsulta(db, context[0])


@router.post("/{id_cita}/presencia", response_model=PresenciaTeleconsultaDTO)
def actualizar_presencia_teleconsulta(
    command: ActualizarPresenciaCommand, db: Session = Depends(get_db),
    context=Depends(require_virtual_appointment),
):
    cita, role, user = context
    command_role = command.rol.upper()
    if command_role != role and not (role == "DOCTOR" and command_role == "FINALIZAR" and not command.conectado):
        raise HTTPException(403, "El rol no corresponde al participante")
    return service.actualizar_presencia_teleconsulta(db, cita, command_role, command.conectado, user)


@router.post(
    "/{id_cita}/teleconsulta/receta",
    status_code=status.HTTP_201_CREATED,
    summary="Emitir Receta Médica Digital (CU16) y Consulta HCE (CU28) al finalizar o recetar en teleconsulta",
)
def emitir_receta_teleconsulta_endpoint(
    id_cita: str,
    command: EmitirRecetaTeleconsultaCommand,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
    tenant_id: Optional[int] = Depends(get_current_tenant_id),
):
    client_ip = request.client.host if request.client else "127.0.0.1"
    return service.emitir_receta_teleconsulta(
        db,
        id_cita=id_cita,
        command=command,
        current_user=current_user,
        tenant_id=tenant_id,
        client_ip=client_ip,
    )


@router.get("/{id_cita}/chat/realtime", response_model=List[MensajeRealtimeDTO])
def obtener_mensajes_tiempo_real(context=Depends(require_virtual_appointment)):
    return service.obtener_mensajes_tiempo_real(context[0].id_cita)


@router.post("/{id_cita}/chat/realtime", response_model=List[MensajeRealtimeDTO])
def guardar_mensaje_tiempo_real(
    mensaje: MensajeRealtimeDTO, db: Session = Depends(get_db), context=Depends(require_virtual_appointment),
):
    cita, role, user = context
    if teleconsulta_access.estado_acceso(db, cita, teleconsulta_access.ahora_local()) != "DISPONIBLE":
        raise HTTPException(409, "La sala ya no está disponible")
    data = mensaje.model_dump()
    data.update(esDoctor=role == "DOCTOR", esSistema=False,
                remitente=f"{user.nombres} {user.apellidos or ''}".strip())
    return service.guardar_mensaje_tiempo_real(cita.id_cita, data)


@router.post("/{id_cita}/webrtc/signal", response_model=WebrtcSignalDTO)
def enviar_senal_webrtc(
    command: WebrtcSignalCommand, db: Session = Depends(get_db), context=Depends(require_virtual_appointment),
):
    cita, role, _ = context
    other = "PACIENTE" if role == "DOCTOR" else "DOCTOR"
    if command.de.upper() != role or command.para.upper() != other:
        raise HTTPException(403, "La señal no corresponde al participante")
    if command.tipo.upper() == "FINALIZAR_CONSULTA":
        raise HTTPException(403, "Finaliza la consulta desde el control de la sala")
    if teleconsulta_access.estado_acceso(db, cita, teleconsulta_access.ahora_local()) != "DISPONIBLE":
        raise HTTPException(409, "La sala ya no está disponible")
    if not service.participante_conectado(cita.id_cita, role):
        raise HTTPException(409, "Entra a la sala antes de enviar señales")
    return service.registrar_senal_webrtc(
        cita.id_cita, role, other, command.tipo, command.data,
        peer_id=command.peerId, target_peer_id=command.targetPeerId,
    )


@router.get("/{id_cita}/webrtc/signal", response_model=List[WebrtcSignalDTO])
def obtener_senales_webrtc(para: str = Query(...), context=Depends(require_virtual_appointment)):
    cita, role, _ = context
    if para.upper() != role:
        raise HTTPException(403, "Las señales no corresponden al participante")
    if not service.participante_conectado(cita.id_cita, role):
        return []
    return service.obtener_senales_webrtc(cita.id_cita, role)


@router.delete("/{id_cita}/webrtc/signal")
def limpiar_senales_webrtc(context=Depends(require_virtual_appointment)):
    cita, role, _ = context
    if role != "DOCTOR":
        raise HTTPException(403, "Solo el médico puede limpiar las señales de la sala")
    service.limpiar_senales_webrtc(cita.id_cita)
    return {"ok": True}


@router.get(
    "/teleconsulta/config",
    summary="Obtener configuración WebRTC ICE (STUN/TURN) y límites de sesión (CU14)",
)
def obtener_configuracion_teleconsulta(response: Response, _user: Usuario = Depends(get_current_user)):
    """Retorna los servidores ICE y parámetros de sesión al cliente autenticado."""
    response.headers["Cache-Control"] = "private, no-store"
    from app.core.config import settings
    return {
        "iceServers": settings.webrtc_ice_servers,
        "duracionMaximaMinutos": settings.TELECONSULTA_MAX_DURATION_MINUTES,
        "heartbeatTimeoutSegundos": settings.TELECONSULTA_HEARTBEAT_TIMEOUT_SECONDS,
        "grabacionHabilitada": settings.TELECONSULTA_RECORDING_ENABLED,
    }
