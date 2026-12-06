# CU37 — Ayuda contextual

`POST /api/v1/asistente/ayuda` requiere Bearer. `pantalla` identifica una pantalla conocida y accesible al rol. `mensaje` acepta 500 caracteres. Una solicitud vacía devuelve bienvenida y sugerencias. Puede enviarse `tema` para explicar un ID sugerido, o `pagina` para pedir más opciones de descubrimiento. `mensaje` y `tema` son excluyentes, y `pagina` distinta de cero solo se acepta sin ambos.

`contexto` es un valor opaco opcional devuelto por el servidor. Representa hasta tres temas recientes, caduca a los 30 minutos y se vincula al usuario, JTI, rol efectivo y clínica autenticada. Se omite al iniciar otra conversación. Un valor ajeno, alterado o vencido se ignora. Todas las guías se vuelven a filtrar por permisos. La interfaz conserva hasta 20 mensajes en memoria y limpia el estado ante cambio de usuario, sesión o clínica.

La respuesta incluye `mensaje`, `guias[]` (ID, título, requisitos, pasos, errores, destino y versión), `fuente` (`estatica|gemini`), `intencion` (`descubrir|orientar|abrir|aclarar|reservar|fuera_de_alcance`), `acciones[]`, `tiene_mas`, `puede_reservar` y `contexto`. Solo el backend construye acciones `orientar` por ID de guía, `abrir` por ID de destino y `reservar` con ID fijo `reservar_consulta`. Angular resuelve los destinos en su lista de rutas. `orientar` explica los pasos y `abrir` ofrece un botón de navegación. `reservar` inicia la conversación CU38 existente. El saludo y descubrimiento presentan hasta tres sugerencias, incluidas las acciones. Más opciones pagina el catálogo.

Gemini infiere intención, temas e introducción breve a partir del texto reducido, pantalla y metadatos de guías autorizadas. No recibe archivos, registros clínicos, historial íntegro, IDs de usuario ni credenciales. Se omiten solicitudes con datos sensibles reconocibles y se eliminan identificadores del texto operativo. La introducción de Gemini usa vocabulario conversacional acotado. Los datos, instrucciones y etiquetas de acciones salen del catálogo. No hay instrucciones clínicas, navegación arbitraria ni herramientas de escritura. Ante error de Gemini o salida inválida se ofrece ayuda estática y se señala el respaldo.

Devuelve 401 sin sesión, 403 ante pantalla o tema restringidos y 422 ante identificadores desconocidos o solicitud inválida. CU37 no persiste mensajes ni modifica datos de negocio.

## Guías de laboratorio

`resultados_laboratorio` abre el listado CU11 y requiere `lab_results:read`. La previsualización conserva el requisito adicional `documents:read:lab_results`. `mediciones_laboratorio` dirige al mismo listado para seleccionar un resultado incorporado. Requiere médico activo de la clínica de su sesión y ambos permisos de lectura además de `lab_results:review`. `evolucion_laboratorio` dirige al listado para elegir el resultado vinculado a un paciente. Requiere médico activo y ambos permisos de lectura. La ayuda no forma vínculos con identificadores de pacientes o resultados.
