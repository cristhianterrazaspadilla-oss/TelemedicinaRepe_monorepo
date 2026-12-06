from dataclasses import dataclass

from app.modules.medical_records.laboratory_results.dependencies import (
    PERMISO_DESCARGA, PERMISO_READ, PERMISO_REVIEW,
)

from .schemas import Guide


AUTHENTICATED = frozenset({"global", "admin", "medico", "recepcion", "paciente"})
STAFF = frozenset({"admin", "medico", "recepcion"})
DOCTOR = frozenset({"medico"})
LAB_READ = frozenset({PERMISO_READ, PERMISO_DESCARGA})
LAB_REVIEW = LAB_READ | {PERMISO_REVIEW}
LAB_GUIDES = frozenset({"resultados_laboratorio", "mediciones_laboratorio", "evolucion_laboratorio"})


@dataclass(frozen=True)
class Entry:
    roles: frozenset[str]
    terms: tuple[str, ...]
    guide: Guide
    permissions: frozenset[str] = frozenset()
    active_doctor: bool = False


def entry(destination, roles, terms, title, requirements, steps, errors, *,
          permissions=frozenset(), active_doctor=False):
    return Entry(roles, terms, Guide(
        id=destination, funcion=title, titulo=title, requisitos=requirements,
        pasos=steps, errores=errors, destino=destination,
    ), permissions, active_doctor)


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
    entry("planes", frozenset({"global"}), ("planes", "planes comerciales", "catalogo de planes"),
          "Planes", ["Superadministración global"],
          ["Abre Planes en el panel global y selecciona el plan para revisar sus versiones."],
          ["Comprueba el filtro de estado si falta un plan."]),
    entry("pacientes_panel", STAFF, ("pacientes", "listado de pacientes", "directorio de pacientes"),
          "Pacientes", ["Personal de la clínica activa"],
          ["Abre Pacientes desde el menú lateral.", "Usa el buscador y abre el paciente de tu clínica."],
          ["Verifica la clínica activa y los filtros si no ves el registro."]),
    entry("usuarios_panel", frozenset({"admin"}), ("usuarios", "gestion de usuarios", "cuentas de usuarios"),
          "Usuarios", ["Administración de la clínica activa"],
          ["Abre Usuarios en el menú lateral.", "Localiza la cuenta y consulta las opciones disponibles."],
          ["Comprueba el filtro de estado si la cuenta no aparece."]),
    entry("reportes", frozenset({"admin"}), ("reportes", "reporte", "analitica", "filtros"),
          "Reportes clínicos y administrativos", ["Administración de una clínica activa"],
          ["Abre Reportes en el menú del panel.", "Elige un reporte, configura el período y genera el resultado."],
          ["Si faltan resultados, revisa el período y los filtros de la clínica."]),
    entry("documentos_panel", STAFF, ("documentos", "documento", "expediente"),
          "Documentos clínicos", ["Personal de la clínica"],
          ["Abre Documentos en el panel.", "Selecciona un documento y usa Volver a documentos para regresar."],
          ["Si un documento no aparece, comprueba los filtros y la clínica activa."]),
    entry("resultados_laboratorio", STAFF,
          ("resultados de laboratorio", "resultado de laboratorio", "informe de laboratorio",
           "informes de laboratorio", "analisis de laboratorio"),
          "Consultar resultados de laboratorio", ["Permiso de lectura de resultados"],
          ["Abre Resultados de Laboratorio en el panel y filtra por paciente, fechas o estado.",
           "Abre el resultado. Si tienes permiso de archivo y el resultado está incorporado, pulsa Ver archivo."],
          ["Si el resultado no aparece, comprueba los filtros y la clínica activa."],
          permissions=frozenset({PERMISO_READ})),
    entry("mediciones_laboratorio", DOCTOR,
          ("mediciones de laboratorio", "extraer mediciones", "revisar mediciones",
           "confirmar mediciones", "rectificar mediciones", "rectificar una medicion"),
          "Revisar mediciones de laboratorio", ["Médico activo con permisos de lectura, archivo y revisión"],
          ["Abre Resultados de Laboratorio y selecciona un resultado incorporado.",
           "En Mediciones de laboratorio pulsa Extraer mediciones. Contrasta el borrador con el informe original.",
           "Revisa las filas, guarda el borrador y pulsa Confirmar mediciones.",
           "Para corregir una medición confirmada, pulsa Rectificar e indica el motivo."],
          ["Si la identidad discrepa, comprueba el informe original y verifica la identidad antes de confirmar."],
          permissions=LAB_REVIEW, active_doctor=True),
    entry("evolucion_laboratorio", DOCTOR,
          ("evolucion de laboratorio", "evolucion de las mediciones", "evolucion de mediciones",
           "evolucion de los resultados de laboratorio", "evolucion de resultados de laboratorio",
           "grafica de laboratorio", "abrir informe fuente"),
          "Consultar evolución de laboratorio", ["Médico activo con permisos de lectura y archivo"],
          ["Abre Resultados de Laboratorio y selecciona un resultado vinculado al paciente.",
           "Pulsa Ver evolución de laboratorio y elige el parámetro y el período.",
           "Selecciona un punto o consulta su detalle en la tabla. Pulsa Abrir informe fuente y luego Ver archivo."],
          ["La evolución muestra solo mediciones confirmadas y vigentes de resultados incorporados."],
          permissions=LAB_READ, active_doctor=True),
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
          ["Solicita a administración que revise el permiso si la opción no aparece."], permissions=frozenset({"waitlist:read"})),
    entry("mis_documentos", frozenset({"paciente"}), ("documentos", "documento", "mis documentos"),
          "Mis documentos", ["Paciente autenticado"],
          ["Abre Mis documentos desde la portada o el menú de usuario.", "Selecciona un documento y usa Volver a documentos."],
          ["Si no encuentras el documento, comprueba los filtros."]),
    entry("mis_citas", frozenset({"paciente"}), ("mis citas", "ver citas", "citas pendientes", "cita pendiente", "cita", "citas", "reservar", "reserva", "consulta"),
          "Mis citas", ["Paciente autenticado con ficha de la clínica"],
          ["Abre Mis citas desde la portada.", "Para una nueva consulta, abre el asistente y elige Reservar."],
          ["Una cita pendiente aparece en el listado. El pago tiene su propio recorrido."]),
    entry("especialistas", frozenset({"paciente"}), ("especialista", "especialistas", "busqueda"),
          "Buscar especialistas", ["Paciente autenticado"],
          ["Abre Buscar especialistas desde la portada.", "Filtra por especialidad y revisa los servicios y horarios."],
          ["Amplía el rango de fechas si no hay resultados."]),
)
