# CU37 — Ayuda contextual

`POST /api/v1/asistente/ayuda` requiere Bearer. Entrada `{"pantalla":"reportes","mensaje":"¿Cómo genero un reporte?"}`. `pantalla` es un destino conocido y accesible al rol. `mensaje` admite hasta 500 caracteres y vacío para ver sugerencias. La respuesta incluye `mensaje`, `guias[]` con título, requisitos, pasos, errores, destino, ID y versión, y `fuente` estática o Gemini. El backend obtiene rol, clínica y permisos desde autenticación. Angular resuelve destinos por ID con una lista fija.

Gemini elige entre guías autorizadas usando términos reconocidos y metadatos de esas guías. Se validan IDs, formato y conjunto de opciones. El texto visible y las acciones provienen del catálogo. En caso de ambigüedad se solicita aclaración. Con proveedor indisponible se usa el catálogo estático. El servidor no guarda conversaciones de ayuda. La interfaz limita el historial compartido a 20 mensajes en memoria.

Devuelve 401 sin sesión, 403 ante pantalla restringida y 422 ante pantalla desconocida o solicitud inválida. El endpoint no ejecuta operaciones de negocio, consultas clínicas, búsquedas externas ni herramientas administrativas.
