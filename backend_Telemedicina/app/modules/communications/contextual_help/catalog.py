from dataclasses import dataclass

from .schemas import Guide


AUTHENTICATED = frozenset({"global", "admin", "medico", "recepcion", "paciente"})
STAFF = frozenset({"admin", "medico", "recepcion"})


@dataclass(frozen=True)
class Entry:
    roles: frozenset[str]
    terms: tuple[str, ...]
    guide: Guide
    permission: str | None = None


def entry(destination, roles, terms, title, requirements, steps, errors, permission=None):
    return Entry(roles, terms, Guide(
        id=destination, funcion=title, titulo=title, requisitos=requirements,
        pasos=steps, errores=errors, destino=destination,
    ), permission)


CATALOG = (
    entry("panel_global", frozenset({"global"}), ("gestion institucional", "entidades", "panel global"),
          "Gestión institucional", ["Superadministración global"],
          ["Desde la portada, abre Panel global.", "Selecciona Gestión institucional."],
          ["Para el registro directo usa Directorio y alta de clínicas."]),
    entry("clinicas", frozenset({"global"}), ("clinicas", "alta directa", "directorio"),
          "Directorio y alta de clínicas", ["Superadministración global"],
          ["En el menú del panel, abre Directorio y alta de clínicas.", "Usa la acción de registro para un alta directa."],
          ["Abre Solicitudes de ingreso para revisar una solicitud institucional."]),
    entry("solicitudes", frozenset({"global"}), ("solicitudes", "solicitud de ingreso"),
          "Solicitudes de ingreso", ["Superadministración global"],
          ["Abre Solicitudes de ingreso en el panel.", "Selecciona una solicitud para revisar su detalle."],
          ["Si la bandeja está vacía, comprueba el filtro de estado."]),
    entry("reportes", frozenset({"admin"}), ("reportes", "reporte", "analitica", "filtros"),
          "Reportes clínicos y administrativos", ["Administración de una clínica activa"],
          ["Abre Reportes en el menú del panel.", "Elige un reporte, configura el período y genera el resultado."],
          ["Si faltan resultados, revisa el período y los filtros de la clínica."]),
    entry("documentos_panel", STAFF, ("documentos", "documento", "expediente"),
          "Documentos clínicos", ["Personal de la clínica"],
          ["Abre Documentos en el panel.", "Selecciona un documento y usa Volver a documentos para regresar."],
          ["Si un documento no aparece, comprueba los filtros y la clínica activa."]),
    entry("agenda", STAFF, ("agenda", "horarios", "bloqueos"),
          "Agenda médica", ["Administración, medicina o recepción"],
          ["Abre Agenda en el menú lateral.", "Medicina y recepción pueden seleccionar servicio y fecha para consultar la agenda. Administración revisa los bloqueos."],
          ["Una agenda puede estar vacía si el médico carece de horarios activos para el servicio."]),
    entry("consultas", STAFF, ("consultas", "listado de citas", "reprogramar cita"),
          "Consultas del panel", ["Personal de la clínica"],
          ["Abre Consultas en el panel.", "Usa los filtros para localizar la cita."],
          ["El listado depende de la clínica y del rol de la sesión."]),
    entry("inicio_medico", frozenset({"medico"}), ("panel medico", "inicio medico", "regresar al panel"),
          "Inicio médico", ["Perfil médico con clínica activa"],
          ["Desde la portada abre Panel Médico.", "Usa el menú lateral para acceder a Agenda, Documentos y Consultas."],
          ["Si todavía falta aceptar la invitación, abre Mis vínculos en el menú de usuario."]),
    entry("lista_espera", STAFF, ("lista de espera", "turno liberado"),
          "Lista de espera", ["Permiso waitlist:read"],
          ["Abre Lista de espera en el menú lateral.", "Revisa los registros visibles de la clínica."],
          ["Solicita a administración que revise el permiso si la opción no aparece."], "waitlist:read"),
    entry("mis_documentos", frozenset({"paciente"}), ("documentos", "documento", "mis documentos"),
          "Mis documentos", ["Paciente autenticado"],
          ["Abre Mis documentos desde la portada o el menú de usuario.", "Selecciona un documento y usa Volver a documentos."],
          ["Si no encuentras el documento, comprueba los filtros."]),
    entry("mis_citas", frozenset({"paciente"}), ("cita", "citas", "reservar", "reserva", "consulta"),
          "Mis citas", ["Paciente autenticado con ficha de la clínica"],
          ["Abre Mis citas desde la portada.", "Para una nueva consulta, abre el asistente y elige Reservar."],
          ["Una cita pendiente aparece en el listado. El pago tiene su propio recorrido."]),
    entry("especialistas", frozenset({"paciente"}), ("especialista", "especialistas", "busqueda"),
          "Buscar especialistas", ["Paciente autenticado"],
          ["Abre Buscar especialistas desde la portada.", "Filtra por especialidad y revisa los servicios y horarios."],
          ["Amplía el rango de fechas si no hay resultados."]),
)
