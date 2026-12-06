# CU37 · Orientación por pantalla y consultas breves

## Roles, destinos y operaciones

Cada guía del catálogo tiene propósito, requisitos, pasos iniciales y una diferencia o condición frecuente. Angular resuelve sus identificadores en `help-guides.ts`. El enlace abre el listado o la vista autorizada y sus guards conservan el control de acceso. Los registros individuales de otras personas permanecen bajo los controles del módulo de origen.

| Rol | Pantallas que puede explicar y abrir | Datos que puede consultar en el chat |
| --- | --- | --- |
| Superadministrador | Gestión institucional `/admin/tenants`, Directorio y alta de clínicas `/admin/clinicas`, Solicitudes de ingreso `/admin/tenant-requests`, Planes `/admin/planes` | Orientación de las funciones globales |
| Administrador | Panel `/admin/dashboard`, Usuarios `/admin/usuarios`, Roles `/admin/roles`, Médicos y Vinculaciones `/admin/medicos[/vinculaciones]`, Pacientes y acceso a HCE `/admin/pacientes`, Agenda `/admin/agenda`, Consulta virtual `/admin/consulta-virtual`, Consultas `/admin/consultas`, Reportes `/admin/reportes`, Bitácora `/admin/bitacora`, Suscripción `/admin/suscripcion`, Consumo `/admin/consumo`, Solicitar baja `/admin/solicitar-baja`, Configuración `/admin/configuracion-entidad`, Copias de seguridad `/admin/backups`, Medicamentos `/admin/medicamentos`, Notificaciones y apartados clínicos con permisos | Citas de la clínica seleccionada para un día, documentos permitidos y lista de espera si tiene acceso |
| Médico | Inicio médico `/admin/inicio-medico`, Mis vínculos `/mis-vinculaciones-medico`, Perfil `/mi-perfil-medico`, Agenda, Fila virtual `/admin/cola`, Consultas, Pacientes, Fichas `/admin/fichas`, HCE desde el paciente, Recetas `/admin/recetas`, Tratamientos `/admin/tratamientos`, Teleconsulta `/admin/teleconsulta`, Notificaciones y apartados clínicos con permisos. Asistencia de tratamiento `/ia-asistente` aparece con ambos permisos existentes | Próximas citas asignadas, citas propias de la agenda del día indicado, metadatos de documentos y lista de espera cuando el alcance y permisos coinciden |
| Recepción | Agenda, Fila virtual, Consultas, Pacientes, Fichas, Notificaciones y apartados clínicos con permisos | Citas de la clínica para el día indicado, metadatos permitidos de documentos y lista de espera según permiso. Los resultados de laboratorio están excluidos de las tarjetas de documentos |
| Paciente | Buscar especialistas `/especialistas`, Mis citas `/mis-citas`, Mis documentos `/mis-documentos`, Reservar turno en `/fichas/nueva`, Mi historia clínica desde la portada, Consultas IA `/pacientes/triage`, Recetas `/recetas`, Tratamientos `/tratamientos`, Mi turno `/mi-cola`, Mi lista de espera `/mi-lista-espera`, Pagos `/pagos`, Notificaciones `/notificaciones` y acceso a la teleconsulta desde una cita habilitada | Próximas citas o citas pendientes propias, metadatos de documentos propios, solicitudes propias de espera con permiso. Puede iniciar CU38 para reservar con confirmación por botón |

Apartados clínicos con permisos del personal:

- `/admin/lista-espera` exige `waitlist:read`. Fila virtual corresponde a citas del día en atención. Lista de espera corresponde a solicitudes de un turno que aún buscan disponibilidad.
- `/admin/ordenes-laboratorio` exige `lab_orders:read`. Las órdenes son solicitudes de prueba. Resultados de Laboratorio maneja informes recibidos.
- `/admin/resultados-laboratorio` usa los permisos `lab_results:read|create|review|sync` según pantalla. La guía de mediciones exige un médico activo con permiso de revisión y lectura de documentos de laboratorio. La evolución exige médico activo y ambos permisos de lectura. Las guías siguen en el listado y el detalle se abre mediante el módulo de origen.
- `/admin/documentos` usa `documents:search` para la consulta y verifica el permiso de lectura correspondiente a cada tipo. Mis documentos aplica titularidad. El chat presenta tipo y fecha, sin título libre, URL, contenido ni datos del paciente. Documentos y espera se ofrecen para la clínica de la cuenta, porque los listados actuales de ambos dominios todavía aplican parte del RBAC al rol base. Citas y agenda diaria sí aplican el contexto de vínculos médicos CU29.
- Consulta virtual y Teleconsulta ofrecen explicación y acceso. Agenda organiza horarios, servicios y disponibilidad. Citas muestra reservas existentes. La operación Agenda en el chat resume las citas asignadas en la fecha y abre el filtro del listado Consultas.

Los permisos y requisitos del catálogo describen las vistas verificadas. Acciones sobre un resultado, paciente, ficha, receta o teleconsulta requieren elegir un registro autorizado en su módulo de origen.

## Correspondencia para diagramas

| CU | Actor y entrada | Secuencia y salida |
| --- | --- | --- |
| CU37 orientación | Sesión autenticada, pantalla y pregunta | `AssistantPanel.help` → `AssistantApi.help` → `contextual_help/router.py::help_message` → `service.py::answer`. Filtra `catalog.py`, valida `GuideSelection` y construye `Guide` y `HelpAction`. `help-guides.ts` resuelve destinos. |
| CU37 consulta | Actor autorizado, pregunta y contexto anterior | `answer` solicita interpretación estructurada a `core/conversational_ai.py::select_guides`; `queries.py::query_hint` acota la selección y `queries.py::execute` valida filtros y llama a `consultas/service.py::resumir_citas`, `clinical_documents/service.py::recent_document_metadata` o `lista_espera/service.py::listar_inscripciones`. `context.py` vincula filtros, tema y posición a la sesión. Angular presenta `HelpRecord` y transfiere filtros de citas. |
| CU38 reserva | Paciente y preferencias | `AssistantPanel` pausa o retoma el borrador, `appointments/conversational_booking` controla opciones y propuesta, y el botón llama `confirm`. La persistencia sigue en CU25 y el recibo habilita Mis citas. |

## Demostración local

Usa [Angular de demostración](http://127.0.0.1:4217/login). Las siguientes cuentas existen exclusivamente en el fixture local bajo `@telemedicina.com`.

| Cuenta | Contraseña ficticia |
| --- | --- |
| `anapaciente1`, `mariopaciente2`, `elenapaciente3` | `paciente123` |
| `elisamedico1`, `diegomedico2`, `tomasmedico3` | `medico123` |
| `pedroadmin1`, `rosaadmin1` | `admin123` |
| `luciarecepcion1` | `recepcion123` |

1. Como Ana abre Mis citas y pregunta «Soy nuevo, ¿cómo empiezo aquí?». Revisa que explique la pantalla actual.
2. Pregunta «¿Cuáles son mis dos próximas citas pendientes?». El fixture devuelve dos horas 09:00 en días distintos. «¿Y la siguiente?» muestra 11:00. «¿Y mañana?» conserva pendiente y cambia la fecha. «Muéstrame todas» mantiene el contexto y abre Mis citas con fecha o estado.
3. «¿Qué documentos tengo disponibles?» muestra Certificado y Receta. «Dame un resumen de mi lista de espera» muestra una solicitud propia.
4. Como Elisa pregunta «¿Qué hay en mi agenda mañana?» y «¿Qué diferencia hay entre agenda y citas?». Espera las citas propias del día y una explicación separada de ambos apartados. «¿Cómo consulto los resultados de laboratorio?» y «¿Y cómo entro?» conservan el destino al listado.
5. Como Lucía pregunta por las próximas citas de la clínica y responde «Mañana». Debe pedirse la fecha y después mostrar las citas de esa clínica. El registro de las 08:00 de Brisa queda fuera.
6. Como Rosa, pide «¿Qué puedes hacer?» y recorre Más opciones. Como paciente, abre Reservar, pausa con una consulta de citas y retoma el borrador. Detén la demostración en el resumen.

El fixture crea metadatos de documentos sin archivos. Las fechas se calculan al sembrar la base. Si han pasado varios días desde la siembra, usa fecha explícita de una tarjeta o prepara el fixture en una base local nueva según las instrucciones.

### Volver a iniciar

Usa el clúster PostgreSQL local del registro de continuidad. La base ficticia es `cu37_consultas`, en `127.0.0.1:55443`. Solo para prepararla por primera vez, créala con `createdb`, fija `DATABASE_URL` como abajo y ejecuta `python -m alembic upgrade head` y `python -m scripts.seed_cu37_local` desde el backend. No hay migración nueva en este cambio.

Desde `backend_Telemedicina`, con las dependencias instaladas y las variables de Gemini del `.env` local:

```powershell
$env:DATABASE_URL = 'postgresql://postgres@127.0.0.1:55443/cu37_consultas'
$env:OUTBOX_ENTREGA_ACTIVA = 'false'
$env:OUTBOX_WORKER_ACTIVO = 'false'
$env:SUBSCRIPTION_CYCLE_WORKER_ENABLED = 'false'
$env:BILLING_CU36_WORKER_ENABLED = 'false'
$env:EMAIL_ENABLED = 'false'
$env:SMS_PROVIDER = 'console'
$env:STORAGE_BACKEND = 'local'
$env:STORAGE_LOCAL_DIR = Join-Path $env:TEMP 'cu37_consultas_storage'
$env:CORS_ORIGINS = 'http://127.0.0.1:4217,http://localhost:4217'
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --lifespan off
```

Desde `frontend_Telemedicina`, instala dependencias con `npm.cmd ci` si faltan. Inicia `npm.cmd start -- --host 127.0.0.1 --port 4217`.

### Repetición acotada de interpretación y reserva

- Ana, `anapaciente1@telemedicina.com` / `paciente123`. Abre Asistente y verifica los accesos arriba, separados de la bienvenida. Compara «¿Qué significa estar en lista de espera?» con «¿Tengo alguna solicitud en lista de espera?». La primera explica; la segunda consulta. Continúa con «¿Qué hago después?» para comprobar el tema activo.
- Lucía, `luciarecepcion1@telemedicina.com` / `recepcion123`. «¿Cómo saco un informe estadístico de la clínica?» identifica Reportes e indica la restricción.
- Pedro, `pedroadmin1@telemedicina.com` / `admin123`. «¿Qué diferencia hay entre fila virtual y lista de espera?» explica ambos propósitos y enlaza solo Lista de espera. Con Lucía, ambas acciones están habilitadas.
- De nuevo como Ana, abre Reservar. Introduce **08/12/2026**, **Medicina familiar ficticia CU37**, **Tarde**, **Presencial**. Verifica **Consulta CU37** con Elisa o Diego a las **14:00** y **14:30**, de 30 min y **100 BOB**. Selecciona un turno para ver el resumen y detén ahí la demostración. Si la fecha ya pasó, usa un martes futuro y vuelve a comprobar la disponibilidad.
