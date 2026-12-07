import logging
from collections.abc import Callable

from fastapi import HTTPException, status
from datetime import date, datetime, time
from typing import List, Optional
from sqlalchemy import exists, or_, select
from sqlalchemy.orm import Session, joinedload

from app.modules.appointments.availability import bloquear_agenda_medico, hora_local
from app.modules.appointments.consultas.availability import Turno, modalidad, turnos_agenda, validar_turno
from app.modules.appointments.doctor_entity_links.compat import cu29_tables_available
from app.modules.appointments.doctor_entity_links.models import VinculacionMedicoEntidad
from app.modules.appointments.models import Cita, Medico, Especialidad
from app.modules.appointments.doctor_entity_links.context import (
    resolve_active_medical_link_for_tenant,
)
from app.modules.appointments.consultas.schemas import (
    CitaCreate,
    CitaListResponse,
    CitaResponse,
    CitaUpdate,
    HorarioSlot,
)
from app.modules.medical_records.fichas.models import FichaClinica
from app.modules.medical_records.models import Paciente
from app.modules.auth.models import Clinica, Usuario
from app.core.multitenancy import is_super_admin
from app.core.tenant_status import CANONICAL_SUSPENDED, canonical_tenant_status

logger = logging.getLogger(__name__)

def formatear_cita_response(cita: Cita) -> CitaResponse:
    paciente_nombre = ""
    paciente_ci = ""
    paciente_iniciales = "PA"
    if getattr(cita, "paciente", None):
        paciente_nombre = f"{cita.paciente.nombres} {cita.paciente.apellidos}".strip()
        paciente_ci = f"ID: {cita.paciente.ci}"
        if getattr(cita.paciente, "complemento", None):
            paciente_ci += f"-{cita.paciente.complemento}"

        partes_nombre = cita.paciente.nombres.split() if cita.paciente.nombres else []
        partes_apellido = cita.paciente.apellidos.split() if cita.paciente.apellidos else []
        ini_n = partes_nombre[0][0].upper() if partes_nombre else ""
        ini_a = partes_apellido[0][0].upper() if partes_apellido else ""
        paciente_iniciales = f"{ini_n}{ini_a}" or "PA"

    medico_nombre = ""
    if getattr(cita, "medico", None):
        if getattr(cita.medico, "usuario", None):
            u_nombres = (cita.medico.usuario.nombres or "").strip()
            u_apellidos = (cita.medico.usuario.apellidos or "").strip()
            nombre_completo = f"{u_nombres} {u_apellidos}".strip()
            if nombre_completo.lower().startswith("dr.") or nombre_completo.lower().startswith("dra.") or nombre_completo.lower().startswith("dr(a)."):
                medico_nombre = nombre_completo
            else:
                medico_nombre = f"Dr. {nombre_completo}".strip()
        else:
            medico_nombre = f"Médico Matrícula: {getattr(cita.medico, 'matricula_profesional', cita.id_medico)}"

    especialidad_nombre = ""
    if getattr(cita, "especialidad", None):
        especialidad_nombre = cita.especialidad.nombre
    elif getattr(cita, "medico", None) and getattr(cita.medico, "especialidades", None):
        for me in cita.medico.especialidades:
            if getattr(me, "especialidad", None):
                especialidad_nombre = me.especialidad.nombre
                if getattr(me, "es_principal", False):
                    break

    created_dt = getattr(cita, "created_at", None) or getattr(cita, "fecha_creacion", None) or datetime.now()
    updated_dt = getattr(cita, "updated_at", None) or created_dt

    return CitaResponse(
        id_cita=cita.id_cita,
        id_paciente=cita.id_paciente,
        id_medico=cita.id_medico,
        id_especialidad=cita.id_especialidad,
        fecha_cita=cita.fecha_cita,
        hora_inicio=cita.hora_inicio,
        hora_fin=cita.hora_fin,
        motivo=cita.motivo,
        estado=cita.estado or "PENDIENTE",
        tipo_consulta=getattr(cita, "tipo_consulta", None) or getattr(cita, "modalidad", None) or "TELEMEDICINA",
        notas=cita.notas,
        paciente_nombre=paciente_nombre,
        paciente_ci=paciente_ci,
        paciente_iniciales=paciente_iniciales,
        medico_nombre=medico_nombre,
        especialidad_nombre=especialidad_nombre,
        created_at=created_dt,
        updated_at=updated_dt,
    )


def _rol_efectivo(db: Session, user: Usuario, tenant_id: int) -> str:
    """Rol operativo de la entidad seleccionada, sin caer al rol global."""
    contexto = resolve_active_medical_link_for_tenant(db, user, tenant_id)
    if contexto is not None:
        nombres = {(rol or "").strip().upper() for rol in contexto.roles}
        if nombres & {"ADMIN", "ADMINISTRADOR", "ADMINISTRACION"}:
            return "ADMIN"
        if nombres & {"MEDICO", "MÉDICO", "MEDICO_ESPECIALISTA"}:
            return "MEDICO"
        if "RECEPCION" in nombres or "RECEPCIÓN" in nombres:
            return "RECEPCION"
        return ""
    nombre = (getattr(user, "rol", "") or "").strip().upper()
    if nombre in {"ADMIN", "ADMINISTRADOR", "ADMINISTRACION"}:
        return "ADMIN"
    if nombre in {"MEDICO", "MÉDICO", "MEDICO_ESPECIALISTA"}:
        return "MEDICO"
    if nombre in {"RECEPCION", "RECEPCIÓN"}:
        return "RECEPCION"
    if nombre == "PACIENTE":
        return "PACIENTE"
    return ""


def _medico_en_clinica(db: Session, id_medico: int, tenant_id: int) -> Medico:
    pertenencia = or_(Medico.id_clinica == tenant_id, Usuario.id_clinica == tenant_id)
    if cu29_tables_available(db):
        vinculos = select(VinculacionMedicoEntidad.id_vinculacion).where(
            VinculacionMedicoEntidad.id_medico == Medico.id_medico
        )
        pertenencia = or_(
            exists(vinculos.where(
                VinculacionMedicoEntidad.id_clinica == tenant_id,
                VinculacionMedicoEntidad.estado == "ACTIVO",
            )),
            ~exists(vinculos) & pertenencia,
        )
    medico = db.scalar(select(Medico).join(Usuario).where(
        Medico.id_medico == id_medico, pertenencia,
    ))
    if medico is None or (medico.estado or "").lower() != "activo":
        raise HTTPException(404, "Médico no encontrado en la clínica")
    return medico


def _paciente_en_clinica(db: Session, id_paciente: int, tenant_id: int) -> Paciente:
    paciente = db.scalar(select(Paciente).where(
        Paciente.id_paciente == id_paciente, Paciente.id_clinica == tenant_id
    ))
    if paciente is None:
        raise HTTPException(404, "Paciente no encontrado en la clínica")
    return paciente


def _es_paciente_propio(db: Session, id_paciente: int, user: Usuario, tenant_id: int) -> bool:
    return db.scalar(select(Paciente.id_paciente).where(
        Paciente.id_paciente == id_paciente,
        Paciente.id_clinica == tenant_id,
        Paciente.id_usuario == user.id_usuario,
    )) is not None


def _id_medico_propio(db: Session, user: Usuario, tenant_id: int) -> int | None:
    contexto = resolve_active_medical_link_for_tenant(db, user, tenant_id)
    if contexto is not None:
        return contexto.link.id_medico
    return db.scalar(select(Medico.id_medico).where(Medico.id_usuario == user.id_usuario))


def verificar_rol_citas(db: Session, user: Usuario, tenant_id: int) -> str:
    rol = _rol_efectivo(db, user, tenant_id)
    if is_super_admin(user) or rol not in {"PACIENTE", "ADMIN", "MEDICO", "RECEPCION"}:
        raise HTTPException(403, "Rol no autorizado para gestionar citas")
    return rol


def _verificar_acceso_cita(db: Session, cita: Cita, user: Usuario, tenant_id: int) -> None:
    rol = verificar_rol_citas(db, user, tenant_id)
    if (
        (rol == "MEDICO" and cita.id_medico != _id_medico_propio(db, user, tenant_id))
        or (rol == "PACIENTE" and not _es_paciente_propio(db, cita.id_paciente, user, tenant_id))
    ):
        raise HTTPException(404, "Cita no encontrada")


def _validar_medico_propio(db: Session, user: Usuario, tenant_id: int, rol: str, id_medico: int) -> None:
    if rol == "MEDICO" and _id_medico_propio(db, user, tenant_id) != id_medico:
        raise HTTPException(403, "Solo puedes gestionar tus propias citas")


def _validar_clinica_activa(db: Session, tenant_id: int) -> None:
    clinica = db.get(Clinica, tenant_id)
    if clinica and canonical_tenant_status(clinica.estado) == CANONICAL_SUSPENDED:
        raise HTTPException(403, "Operación no permitida: la clínica se encuentra suspendida")


def _hora_texto(hora: time) -> str:
    return hora.isoformat(timespec="minutes" if not hora.second and not hora.microsecond else "auto")


def _aplicar_turno(cita: Cita, turno: Turno) -> None:
    cita.id_servicio = turno.id_servicio
    cita.hora_inicio = _hora_texto(turno.inicio)
    cita.hora_fin = _hora_texto(turno.fin)
    cita.fecha_hora_inicio = datetime.combine(cita.fecha_cita, turno.inicio)
    cita.fecha_hora_fin = datetime.combine(cita.fecha_cita, turno.fin)


def _estado_solicitado(estado: str, anterior: str | None = None) -> str:
    estado = estado.strip().upper()
    if estado != anterior and estado not in {"PENDIENTE", "CONFIRMADA", "COMPLETADA", "CANCELADA"}:
        raise HTTPException(422, "Estado de cita inválido")
    return estado


def crear_cita(
    db: Session, datos: CitaCreate, *, tenant_id: int, current_user: Usuario,
    antes_de_confirmar: Callable[[Cita], None] | None = None,
) -> CitaResponse:
    rol = verificar_rol_citas(db, current_user, tenant_id)
    if rol == "PACIENTE" and not _es_paciente_propio(db, datos.id_paciente, current_user, tenant_id):
        raise HTTPException(403, "Solo puedes reservar para tu ficha de paciente")
    paciente = _paciente_en_clinica(db, datos.id_paciente, tenant_id)
    _validar_medico_propio(db, current_user, tenant_id, rol, datos.id_medico)
    medico = _medico_en_clinica(db, datos.id_medico, tenant_id)
    _validar_clinica_activa(db, tenant_id)
    tipo_consulta = datos.tipo_consulta or "TELEMEDICINA"
    estado = _estado_solicitado(datos.estado or "PENDIENTE")
    if rol == "PACIENTE" and estado != "PENDIENTE":
        raise HTTPException(403, "La reserva del paciente debe comenzar pendiente")
    if estado == "CANCELADA":
        raise HTTPException(422, "No se puede crear una cita cancelada")
    bloquear_agenda_medico(db, datos.id_medico)
    turno = validar_turno(
        db, tenant_id=tenant_id, id_medico=datos.id_medico, fecha=datos.fecha_cita,
        hora_inicio=datos.hora_inicio, hora_fin=datos.hora_fin, tipo_consulta=tipo_consulta,
        id_servicio=datos.id_servicio,
    )
    nueva_cita = Cita(
        id_clinica=tenant_id,
        id_paciente=paciente.id_paciente,
        id_medico=medico.id_medico,
        id_especialidad=datos.id_especialidad,
        fecha_cita=datos.fecha_cita,
        modalidad=tipo_consulta,
        motivo=datos.motivo,
        estado=estado,
        tipo_consulta=tipo_consulta,
        notas=datos.notas,
    )
    _aplicar_turno(nueva_cita, turno)
    db.add(nueva_cita)
    if antes_de_confirmar is not None:
        db.flush()
        antes_de_confirmar(nueva_cita)
    db.commit()
    db.refresh(nueva_cita)
    from app.modules.communications.notificaciones.hooks import notificar_cita_creada
    notificar_cita_creada(db, nueva_cita, paciente, medico)
    return formatear_cita_response(nueva_cita)


def obtener_cita_por_id(
    db: Session,
    id_cita: int,
    *,
    tenant_id: int,
    current_user: Optional[Usuario] = None,
) -> Optional[Cita]:
    cita = (
        db.query(Cita)
        .options(
            joinedload(Cita.paciente),
            joinedload(Cita.medico).joinedload(Medico.usuario),
            joinedload(Cita.especialidad),
        )
        .filter(
            Cita.id_cita == id_cita,
            Cita.id_clinica == tenant_id,
            Cita.paciente.has(Paciente.id_clinica == tenant_id),
        )
        .first()
    )
    if cita is not None and current_user is not None:
        _verificar_acceso_cita(db, cita, current_user, tenant_id)
    return cita


def alcance_listado_citas(db, query, tenant_id, current_user):
    if tenant_id is not None:
        query = query.filter(Cita.id_clinica == tenant_id, Paciente.id_clinica == tenant_id)
    if tenant_id is None or current_user is None:
        return query
    rol = verificar_rol_citas(db, current_user, tenant_id)
    if rol == "MEDICO":
        id_medico = _id_medico_propio(db, current_user, tenant_id)
        return query.filter(Cita.id_medico == id_medico) if id_medico else query.filter(False)
    if rol == "PACIENTE":
        return query.filter(Paciente.id_usuario == current_user.id_usuario)
    return query


def resumir_citas(
    db: Session, user: Usuario, tenant_id: int, *, fecha: date | None, desde: datetime | None,
    estado: str | None, offset: int, limite: int,
):
    stmt = alcance_listado_citas(
        db, select(Cita).join(Cita.paciente).join(Cita.medico).options(
            joinedload(Cita.medico).joinedload(Medico.usuario), joinedload(Cita.especialidad),
        ), tenant_id, user,
    )
    if fecha:
        stmt = stmt.where(Cita.fecha_cita == fecha)
    if desde:
        stmt = stmt.where(or_(
            Cita.fecha_cita > desde.date(),
            (Cita.fecha_cita == desde.date()) & (Cita.hora_inicio >= desde.strftime("%H:%M")),
        ))
    if estado:
        stmt = stmt.where(Cita.estado == estado)
    elif desde:
        stmt = stmt.where(Cita.estado.in_(("PENDIENTE", "CONFIRMADA")))
    return db.scalars(
        stmt.order_by(Cita.fecha_cita, Cita.hora_inicio, Cita.id_cita).offset(offset).limit(limite)
    ).all()


def listar_citas(
    db: Session,
    q: Optional[str] = None,
    fecha: Optional[date] = None,
    estado: Optional[str] = None,
    id_medico: Optional[int] = None,
    id_paciente: Optional[int] = None,
    tipo_consulta: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
    tenant_id: Optional[int] = None,
    current_user: Optional[Usuario] = None,
) -> CitaListResponse:
    query = (
        db.query(Cita)
        .join(Paciente, Cita.id_paciente == Paciente.id_paciente)
        .join(Medico, Cita.id_medico == Medico.id_medico)
        .outerjoin(Usuario, Medico.id_usuario == Usuario.id_usuario)
        .outerjoin(Especialidad, Cita.id_especialidad == Especialidad.id_especialidad)
        .options(
            joinedload(Cita.paciente),
            joinedload(Cita.medico).joinedload(Medico.usuario),
            joinedload(Cita.especialidad),
        )
    )
    query = alcance_listado_citas(db, query, tenant_id, current_user)

    if q and q.strip():
        search = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Paciente.nombres.ilike(search),
                Paciente.apellidos.ilike(search),
                Paciente.ci.ilike(search),
                Usuario.nombres.ilike(search),
                Usuario.apellidos.ilike(search),
                Especialidad.nombre.ilike(search),
                Cita.motivo.ilike(search),
            )
        )

    if fecha:
        query = query.filter(Cita.fecha_cita == fecha)

    if estado and estado.strip() and estado.upper() != "TODOS":
        query = query.filter(Cita.estado == estado.strip().upper())

    if id_medico:
        query = query.filter(Cita.id_medico == id_medico)

    if id_paciente:
        query = query.filter(Cita.id_paciente == id_paciente)

    if tipo_consulta and tipo_consulta.strip() and tipo_consulta.upper() != 'TODOS':
        tipo = tipo_consulta.strip().upper()
        query = query.filter(or_(Cita.tipo_consulta == tipo, Cita.modalidad == tipo))

    total = query.count()
    offset = (page - 1) * page_size
    citas = query.order_by(Cita.fecha_cita.desc(), Cita.hora_inicio.asc()).offset(offset).limit(page_size).all()

    items = [formatear_cita_response(c) for c in citas]

    return CitaListResponse(
        total=total,
        page=page,
        page_size=page_size,
        items=items
    )


def _reasignar_lista_espera(db: Session, cita: Cita, origen: str) -> None:
    """Hook CU07: intenta reasignar el cupo liberado sin afectar la operación.

    Un fallo en la reasignación nunca revierte la cancelación o eliminación
    que la originó. La sesión se restaura para no dejar una transacción sucia.
    """
    try:
        from app.modules.appointments.lista_espera.service import (
            reasignar_por_cancelacion,
        )

        reasignar_por_cancelacion(db, cita)
    except Exception as exc:  # noqa: BLE001 - best effort deliberado
        db.rollback()
        logger.warning(
            "CU07: no se pudo reasignar el cupo (%s): %s",
            origen,
            exc,
        )


def actualizar_cita(
    db: Session,
    id_cita: int,
    datos: CitaUpdate,
    *,
    tenant_id: Optional[int] = None,
    current_user: Optional[Usuario] = None,
) -> Optional[CitaResponse]:
    consulta = select(Cita).where(Cita.id_cita == id_cita).with_for_update()
    if tenant_id is not None:
        consulta = consulta.where(Cita.id_clinica == tenant_id, Cita.paciente.has(Paciente.id_clinica == tenant_id))
    cita = db.scalar(consulta)
    if cita is None:
        return None
    if current_user is not None:
        _verificar_acceso_cita(db, cita, current_user, tenant_id)
    tenant_id = cita.id_clinica
    estado_anterior = (cita.estado or "").strip().upper()
    cambios = datos.model_dump(exclude_none=True)
    if "estado" in cambios:
        cambios["estado"] = _estado_solicitado(cambios["estado"], estado_anterior)
    estado_nuevo = cambios.get("estado", estado_anterior)
    id_paciente = cambios.get("id_paciente", cita.id_paciente)
    id_medico = cambios.get("id_medico", cita.id_medico)
    tipo_anterior = cita.tipo_consulta or cita.modalidad or "TELEMEDICINA"
    tipo_consulta = cambios.get("tipo_consulta", tipo_anterior)

    cambia_turno = (
        id_medico != cita.id_medico
        or cambios.get("fecha_cita", cita.fecha_cita) != cita.fecha_cita
        or ("hora_inicio" in cambios and hora_local(cambios["hora_inicio"]) != hora_local(cita.hora_inicio))
        or ("hora_fin" in cambios and hora_local(cambios["hora_fin"]) != hora_local(cita.hora_fin))
        or cambios.get("id_servicio", cita.id_servicio) != cita.id_servicio
        or modalidad(tipo_consulta) != modalidad(tipo_anterior)
    )
    if current_user is not None:
        rol = verificar_rol_citas(db, current_user, tenant_id)
        _validar_medico_propio(db, current_user, tenant_id, rol, id_medico)
        if rol == "PACIENTE":
            if id_paciente != cita.id_paciente:
                raise HTTPException(403, "No puedes cambiar la titularidad de la cita")
            if estado_anterior != "PENDIENTE" and (cambia_turno or cambios.keys() - {"estado", "id_paciente"}):
                raise HTTPException(403, "Solo puedes modificar una cita pendiente")
            if estado_nuevo != estado_anterior and (
                estado_nuevo != "CANCELADA" or estado_anterior not in {"PENDIENTE", "CONFIRMADA"}
            ):
                raise HTTPException(403, "No puedes establecer ese estado de cita")
        if id_paciente != cita.id_paciente:
            _paciente_en_clinica(db, id_paciente, tenant_id)

    if (cambia_turno or id_paciente != cita.id_paciente) and db.scalar(select(FichaClinica.id_ficha).where(
        FichaClinica.id_clinica == tenant_id, FichaClinica.id_cita == id_cita, FichaClinica.estado != "CANCELADA",
    ).limit(1)):
        raise HTTPException(409, "Cancela la ficha vinculada antes de cambiar el turno o titular")

    reactivar = estado_anterior in {"CANCELADA", "ELIMINADA"} and estado_nuevo != estado_anterior
    turno = None
    if cambia_turno or reactivar:
        if estado_nuevo in {"CANCELADA", "ELIMINADA"}:
            raise HTTPException(422, "Cancela la cita sin cambiar su horario")
        _validar_clinica_activa(db, tenant_id)
        _medico_en_clinica(db, id_medico, tenant_id)
        bloquear_agenda_medico(db, id_medico)
        turno = validar_turno(
            db, tenant_id=tenant_id, id_medico=id_medico,
            fecha=cambios.get("fecha_cita", cita.fecha_cita),
            hora_inicio=cambios.get("hora_inicio", cita.hora_inicio),
            hora_fin=cambios.get("hora_fin", cita.hora_fin if reactivar and not cambia_turno else None),
            tipo_consulta=tipo_consulta,
            id_servicio=cambios.get("id_servicio", cita.id_servicio if reactivar and not cambia_turno else None),
            excluir_cita=id_cita,
        )

    for campo, valor in cambios.items():
        if campo not in {"hora_inicio", "hora_fin", "id_servicio"}:
            setattr(cita, campo, valor)
    if "tipo_consulta" in cambios:
        cita.modalidad = tipo_consulta
    if turno is not None:
        _aplicar_turno(cita, turno)

    db.commit()
    db.refresh(cita)
    from app.modules.communications.notificaciones.hooks import notificar_cita_actualizada
    if cambia_turno or estado_nuevo != estado_anterior:
        notificar_cita_actualizada(db, cita, estado_nuevo=estado_nuevo, cambio_horario=cambia_turno)

    if (cita.estado or "").upper() == "CANCELADA" and estado_anterior != "CANCELADA":
        _reasignar_lista_espera(db, cita, "cancelacion")

    return formatear_cita_response(cita)


def eliminar_cita(
    db: Session,
    id_cita: int,
    *,
    tenant_id: int,
    current_user: Optional[Usuario] = None,
) -> bool:
    cita = (
        db.query(Cita)
        .filter(
            Cita.id_cita == id_cita,
            Cita.id_clinica == tenant_id,
            Cita.paciente.has(Paciente.id_clinica == tenant_id),
        )
        .first()
    )
    if not cita:
        return False
    if current_user is not None:
        _verificar_acceso_cita(db, cita, current_user, tenant_id)
        if verificar_rol_citas(db, current_user, tenant_id) == "PACIENTE":
            raise HTTPException(403, "Puedes cancelar tu cita, pero no eliminarla")
    cupo = {
        "id_clinica": cita.id_clinica,
        "id_medico": cita.id_medico,
        "id_especialidad": cita.id_especialidad,
        "fecha_cita": cita.fecha_cita,
        "hora_inicio": cita.hora_inicio,
        "hora_fin": cita.hora_fin,
        "id_servicio": cita.id_servicio,
        "id_cita": cita.id_cita,
    }
    db.delete(cita)
    db.commit()

    try:
        from app.modules.appointments.lista_espera.service import reasignar_turno_liberado

        reasignar_turno_liberado(
            db,
            tenant_id=cupo["id_clinica"],
            id_medico=cupo["id_medico"],
            id_especialidad=cupo["id_especialidad"],
            fecha=cupo["fecha_cita"],
            hora_inicio=cupo["hora_inicio"],
            hora_fin=cupo["hora_fin"],
            id_servicio=cupo["id_servicio"],
            origen="ELIMINACION",
        )
    except Exception as exc:  # noqa: BLE001 - best effort deliberado
        db.rollback()
        logger.warning("CU07: no se pudo reasignar el cupo eliminado %s: %s", cupo["id_cita"], exc)
    return True


def obtener_horarios_disponibles(
    db: Session, id_medico: int, fecha: date, *, tenant_id: int,
    tipo_consulta: str | None = None, id_servicio: int | None = None,
) -> list[HorarioSlot]:
    _medico_en_clinica(db, id_medico, tenant_id)
    return [
        HorarioSlot(
            hora=_hora_texto(turno.inicio), hora_fin=_hora_texto(turno.fin),
            id_servicio=turno.id_servicio, disponible=turno.disponible,
        )
        for turno in turnos_agenda(
            db, tenant_id=tenant_id, id_medico=id_medico, fecha=fecha,
            tipo_consulta=tipo_consulta, id_servicio=id_servicio,
        )
    ]
