from datetime import date, datetime, time, timedelta

from sqlalchemy import func, inspect, select
from sqlalchemy.orm import Session

from app.modules.appointments.models import Cita, Medico, ServicioMedico
from app.modules.medical_records.fichas.models import FichaClinica


def hora_local(valor: str | time | None) -> time | None:
    if isinstance(valor, str):
        try:
            valor = time.fromisoformat(valor.strip())
        except ValueError:
            return None
    return valor if isinstance(valor, time) and valor.tzinfo is None else None


def se_solapan(inicio: time, fin: time, otro_inicio: time | None, otro_fin: time | None) -> bool:
    return (
        otro_inicio is None or otro_fin is None or otro_inicio >= otro_fin
        or (inicio < otro_fin and otro_inicio < fin)
    )


def turnos_servicio(servicio: ServicioMedico, fecha: date):
    if servicio.duracion_minutos <= 0:
        return
    paso = timedelta(minutes=servicio.duracion_minutos)
    cursor = datetime.combine(fecha, servicio.hora_inicio)
    cierre = datetime.combine(fecha, servicio.hora_fin)
    while cursor + paso <= cierre:
        yield cursor.time(), (cursor + paso).time()
        cursor += paso


def bloquear_agenda_medico(db: Session, id_medico: int) -> None:
    # Compartido por los escritores de reservas, incluso entre clínicas CU29.
    # PostgreSQL READ COMMITTED vuelve a ver las citas al consultar después del bloqueo.
    db.execute(select(Medico.id_medico).where(Medico.id_medico == id_medico).with_for_update()).scalar_one()


def intervalos_ocupados(
    db: Session, id_medico: int, fecha: date, *, excluir_cita: int | None = None
) -> list[tuple[time | None, time | None]]:
    consulta = select(Cita.hora_inicio, Cita.hora_fin).where(
        Cita.id_medico == id_medico,
        Cita.fecha_cita == fecha,
        func.upper(func.trim(func.coalesce(Cita.estado, ""))).not_in(("CANCELADA", "ELIMINADA")),
    )
    if excluir_cita is not None:
        consulta = consulta.where(Cita.id_cita != excluir_cita)
    horas = list(db.execute(consulta))
    if inspect(db.connection()).has_table(FichaClinica.__tablename__):
        horas.extend(db.execute(select(FichaClinica.hora_inicio, FichaClinica.hora_fin).where(
            FichaClinica.id_medico == id_medico,
            FichaClinica.fecha_atencion == fecha,
            FichaClinica.estado != "CANCELADA",
        )))
    return [(hora_local(inicio), hora_local(fin)) for inicio, fin in horas]
