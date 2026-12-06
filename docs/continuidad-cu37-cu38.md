# CU37 y CU38

## Objetivo y alcance

Entregar ayuda contextual por rol y reserva conversacional para el paciente en los proyectos independientes FastAPI y Angular. Mantener las copias correspondientes en Telemmedicina-SDD. CU18 conserva su implementación. Flutter y CU39–CU47 quedan fuera de esta ronda.

## Hito de diseño

- La propuesta, el diseño y los criterios de aceptación están en `openspec/changes/ayuda-y-reserva-conversacional/`. Los contratos están en `openspec/contracts/`.
- CU37 pertenece a Comunicaciones. El catálogo versionado, la selección de guías y la validación de pantalla y destinos viven en `app/modules/communications/contextual_help/`.
- CU38 pertenece a Citas. `app/modules/appointments/conversational_booking/` administra preferencias, opciones, propuestas y recibos. La creación de citas reutiliza `app/modules/appointments/consultas/service.py` y la agenda existente. Se conserva la sesión síncrona de CU25 para persistir cita y recibo en una transacción.
- Los dos casos comparten `app/core/conversational_ai.py` y el panel en Angular. Gemini recibe únicamente términos y opciones controlados.
- La zona inicial es `America/La_Paz`, configurada con `AI_BOOKING_TIMEZONE`, porque el modelo de clínica carece de zona individual.
- Gemini Developer API devolvió el modelo `gemini-3.5-flash-lite` para la cuenta del backend. La prueba real de CU38 devolvió una llamada válida de preferencias. Durante la prueba se cambió el parámetro de salida de CU37 a `response_json_schema` y el límite de red a 12 segundos. Gemini exigió un mínimo de 10 segundos.

## Base de datos y procesos

- La revisión `cu38_asistente_reservas_033` agrega `asistente_reservas` y un índice por usuario y sesión. La tabla guarda claves foráneas a usuarios y clínicas, JTI, vigencia, revisión, preferencias, opciones, propuesta y recibo. La migración conserva los esquemas de citas y pagos.
- Alembic ejecutó la cadena completa en PostgreSQL 17 aislado. Tras presentar el cambio y recibir autorización, se aplicó solo `cu38_asistente_reservas_033` a `neondb` en `ep-red-pond-bdkpw7r5-pooler.c-8.us-east-2.aws.neon.tech`, comprobando destino, TLS, revisión previa y tabla nueva. Antes de aplicar, había cinco eventos pendientes con cero intentos.
- PostgreSQL 17 aislado usó `127.0.0.1:55438` y `.cu37-pg` para Alembic y las pruebas de FastAPI. Se detuvo tras comprobar el resultado final.
- La demostración usó `127.0.0.1:8000` para la API y `127.0.0.1:4217` para Angular. El lanzador `backend_Telemedicina/scripts/run_neon_first_round.py` desactiva el arranque de tareas y las entregas externas. Al retomar, ambos puertos estaban libres. Las copias de SDD solo contienen la plantilla de configuración.

## Trazabilidad por caso de uso

Las rutas de backend y frontend parten de los proyectos independientes. Las copias de SDD están bajo `Telemmedicina-SDD/` con el mismo camino relativo.

| CU | Actor y entrada | Secuencia y resultado |
|---|---|---|
| CU37 | Usuario autenticado. ID de pantalla y pregunta opcional. | Angular envía la pantalla y la pregunta a `help_message`. El backend resuelve clínica, rol y permisos, y `answer` filtra el catálogo. `select_guides` recibe IDs y coincidencias permitidos. `HelpGuides` presenta las guías verificadas y resuelve cada destino autorizado. |
| CU38 | Paciente autenticado con ficha propia. Preferencias explícitas, opción elegida e ID de propuesta. | `booking_actor` vincula usuario, ficha, clínica y JTI. `message` o `search` resuelven preferencias. `available_slots` usa CU06 y `turnos_agenda`. `propose` guarda la opción exacta y el vencimiento. `confirm` verifica sesión, propuesta y servicio. `crear_cita` valida titularidad, bloquea al médico, revalida el turno y guarda cita y recibo en la misma transacción. El resultado indica ID y estado PENDIENTE y enlaza a Mis citas. |

| CU | Archivo | Métodos y dependencias |
|---|---|---|
| CU37 | `backend_Telemedicina/app/modules/communications/contextual_help/router.py` | `help_message` reutiliza `get_current_user`, `get_current_tenant_id_opcional` y el contexto de vínculos CU29. |
| CU37 | `backend_Telemedicina/app/modules/communications/contextual_help/catalog.py`, `service.py` y `schemas.py` | `CATALOG` contiene funciones, roles, permisos, requisitos, pasos, errores, destinos y versiones. `answer` restringe pantallas y guías; `GuideSelection` limita la salida de Gemini. |
| CU38 | `backend_Telemedicina/app/modules/appointments/conversational_booking/router.py`, `dependencies.py`, `schemas.py` y `models.py` | El router usa `booking_actor` y los esquemas tipados, mientras `BookingConversation` guarda propuesta y recibo. |
| CU38 | `backend_Telemedicina/app/modules/appointments/conversational_booking/preferences.py` y `availability.py` | `parse_message` convierte fechas relativas en la zona configurada, `specialties` recupera el catálogo y `available_slots` reutiliza `specialist_search/service.py::buscar_especialistas` y `consultas/availability.py::turnos_agenda`. CU06 limita la búsqueda al médico de la clínica principal. |
| CU38 | `backend_Telemedicina/app/modules/appointments/conversational_booking/service.py` | `open_conversation`, `read_conversation` y `close_conversation` controlan vigencia y aislamiento. `message` y `search` gestionan revisión y preferencias. `propose` y `confirm` controlan la selección, la concurrencia, el recibo y el reintento. |
| CU38 | `backend_Telemedicina/app/modules/appointments/consultas/service.py` | `crear_cita` ejecuta el flujo convencional de CU25. El nuevo argumento opcional `antes_de_confirmar` permite guardar el recibo durante la misma transacción. |
| CU37 y CU38 | `backend_Telemedicina/app/core/conversational_ai.py` y `backend_Telemedicina/app/core/config.py` | Adaptador compartido. `select_guides` valida JSON y `booking_arguments` valida la única función permitida. |
| CU37 y CU38 | `frontend_Telemedicina/src/app/features/communications/assistant-panel/assistant-panel.ts` y `assistant-api.ts` | El panel mantiene veinte mensajes en memoria, descarta respuestas tardías y utiliza el cliente HTTP del proyecto. |
| CU37 | `frontend_Telemedicina/src/app/features/communications/assistant-panel/help-guides.ts` y `help-guides.html` | Tarjetas de ayuda y catálogo de rutas con `assistantDestination` y `assistantScreen`. |
| CU38 | `frontend_Telemedicina/src/app/features/communications/assistant-panel/booking-options.ts` y `booking-options.html` | Edición separada de preferencias, selección de opción, resumen, confirmación explícita y recibo. El backend decide la disponibilidad. |

## Verificación y demostración

- OpenSpec pasó la validación estricta del cambio. `openspec doctor` reconoció la raíz y `openspec validate --specs` aprobó las 13 especificaciones base con advertencias en casos preexistentes. Angular compiló en producción en ambos proyectos con una advertencia de presupuesto inicial, de aproximadamente 35 kB sobre el umbral de 600 kB.
- Las pruebas aisladas sustituyen al proveedor. FastAPI, Alembic, PostgreSQL y la autenticación ejecutan su implementación. Cubren roles, intentos de inyección, vencimiento, cambio de preferencias, conflicto, concurrencia, recuperación del recibo y separación de cita y pago.
- El adaptador real devolvió guías estructuradas de Reportes y Mis citas, y una llamada válida a `extraer_preferencias`. La API conectada a Neon devolvió `fuente=gemini` tanto en ayuda como en reserva.
- Con el paciente ficticio `paciente.luis@telemedicina.com`, la API creó la cita 228 para el 12/01/2027 a las 09:00, presencial y PENDIENTE. El mismo ID de propuesta devolvió el mismo recibo al reintentar, y el listado de citas confirmó la titularidad. Se verificaron cero pagos nuevos para esa cita y siete eventos pendientes con cero intentos, incluidos los cinco de la ronda anterior.
- En Chrome se comprobaron el panel estrecho, la búsqueda de turnos y el resumen con confirmación explícita. En escritorio se comprobó la guía que navega a Mis documentos. La cita 228 se observó en Mis citas en ambos tamaños. La confirmación que creó la cita se ejecutó por HTTP.
- Al retomar, el inventario encontró Chrome abierto en otra página y el conector de pestañas no estaba disponible. La comprobación de solo lectura en Neon confirmó la revisión, la existencia de la tabla, un solo recibo CU38 para la cita 228, cero pagos y siete eventos pendientes con cero intentos. No se repitió ninguna escritura en Neon.
- Para verificar el clic final sin generar otra cita, se amplió la prueba Angular con `HttpTestingController`. Comprueba el POST de propuesta, que el POST de confirmación solo sale al pulsar el botón, que envía el ID mostrado y que el panel espera el recibo antes de anunciar éxito. La copia de SDD contiene la misma prueba.
- Antes del corte pasaron 30 pruebas de backend y 4 subpruebas, incluidas las regresiones de CU06 y CU25. Al retomar, pasaron las 9 pruebas focalizadas de CU37–CU38 con PostgreSQL aislado y las 3 pruebas Angular con HTTP simulado. Se verificó la igualdad de 26 archivos de la implementación y sus pruebas con SDD, y `git diff --check` pasó en los tres repositorios.

## Guion para la defensa

1. Ejecuta el backend desde `backend_Telemedicina` con `$env:PYTHONPATH=(Get-Location).Path` y `.\.venv\Scripts\python.exe scripts/run_neon_first_round.py ep-red-pond-bdkpw7r5-pooler.c-8.us-east-2.aws.neon.tech`. El lanzador comprueba el host y mantiene desactivados los envíos y trabajos.
2. Ejecuta `npm.cmd start -- --host 127.0.0.1 --port 4217` desde `frontend_Telemedicina`. Abre `http://127.0.0.1:4217/login` y usa la cuenta ficticia ya existente de paciente.
3. Abre Asistente y escribe «Mis citas». Expande la guía y usa su acción. Pregunta por Reportes con el perfil paciente para comprobar que la ayuda solo entrega guías autorizadas. Con un administrador, abre Reportes y vuelve a preguntar por esa pantalla.
4. Abre Reservar y escribe «Cualquier especialidad el 2027-01-12, cualquier franja y cualquier modalidad». También puedes completar Elegir preferencias. Escoge un turno disponible y revisa fecha, zona, hora, médico, modalidad, duración y precio. La cita 228 ocupa el turno de 09:00 usado en la validación.
5. Para verificar invalidación, cambia una preferencia o pulsa Nueva conversación después de preparar un resumen. Una propuesta dura cinco minutos y el turno sigue disponible hasta confirmar.
6. Si la defensa incluye una nueva cita ficticia, elige un turno libre y pulsa Confirmar reserva. Verifica el ID real y el estado PENDIENTE. Abre Mis citas y verifica que el pago sigue separado. El contrato indica cómo repetir el POST con el mismo ID de propuesta para recuperar el resultado sin duplicación.

## Cierre en Chrome · 5 de diciembre de 2026

- En Angular local (puerto 4217), el paciente ficticio abrió el asistente y pidió una consulta presencial el 12/01/2027 por la mañana. Seleccionó el turno libre de 10:00 a 10:30 en `America/La_Paz` y revisó el resumen de 0,00 BOB. Un clic en **Confirmar reserva** devolvió HTTP 200 y mostró «Cita #229 registrada» y «PENDIENTE». La acción **Ir a Mis citas** abrió el listado, donde apareció la ficha `CAR-229` con el mismo horario y la opción de pago disponible.
- Neon confirmó una sola cita nueva y un solo recibo. Cita `229`, conversación `c783881b-5a07-4648-aed6-80c2153cfb1b`, propuesta `f9c23c1a-8bc7-4c04-bfa5-3535daeeedab`. La cita 228 conserva su estado y horario. Ambas citas tienen cero pagos asociados. La revisión sigue en `cu38_asistente_reservas_033`. Los eventos nuevos `76` y `77` quedaron pendientes con cero intentos, igual que los siete anteriores.
- La API local (puerto 8000) se ejecutó con el lanzador de Neon y las entregas desactivadas. Una comprobación directa de `booking_arguments` con la configuración real de Gemini devolvió los argumentos esperados. La interfaz de Chrome no muestra la fuente de cada respuesta.
- Pasó la prueba focalizada de Angular con HTTP simulado. Verifica que un 503 muestra el error sin anunciar éxito, y que el reintento envía el mismo identificador y muestra el recibo únicamente al recibirlo. Se reutilizó la evidencia anterior de idempotencia y rechazo 409 tras cambiar preferencias.
- Para explicar CU37, sigue `help_message` → `answer` → `select_guides` → `HelpGuides`. Para CU38, sigue `booking_actor` → `parse_message` y `available_slots` → `propose` → `AssistantPanel.confirm` → `confirm_booking` → `confirm` y `crear_cita`. La tabla de trazabilidad de arriba enlaza cada paso con su archivo. La prueba focalizada está en `frontend_Telemedicina/src/app/features/communications/assistant-panel/assistant-panel.spec.ts` y su copia SDD.
- El flujo web positivo quedó validado de extremo a extremo. Las pruebas de idempotencia e invalidación se conservan como evidencia automatizada. Siguen vigentes el alcance de búsqueda de CU06 y la advertencia de presupuesto de Angular.



## Ayuda de laboratorio y comprobación publicada

- En la web publicada, la sesión administradora mostró el panel lateral, la guía de Reportes y la ausencia de coincidencias para «¿Cómo consulto los resultados de laboratorio?». El resultado estático coincide con el catálogo anterior y su filtro de términos. La guía no equivale a ejecutar un reporte.
- En `fix/ayuda-laboratorio`, el catálogo versionado cubre consulta CU11, revisión CU39 y evolución CU40. El backend comprueba rol, permisos y perfil médico activo cuando corresponde. Angular resuelve las tres acciones al listado autorizado, donde el usuario selecciona el resultado. Las coincidencias múltiples de laboratorio ofrecen aclaración. El contrato y el cambio OpenSpec documentan el recorrido.
- Pasaron 11 pruebas focalizadas de ayuda y el build Angular. OpenSpec validó 13 capacidades base y el cambio en modo estricto. Persisten 19 advertencias previas de las especificaciones base. Angular conservó la advertencia del presupuesto inicial (635,60 kB ante 600 kB).
- En Vercel se generó un reporte de encuentros con los filtros de la sesión de administración ya abierta. Se mostró el estado válido «No hay registros para el período y filtros seleccionados». Por HTTP en Render, el reporte de citas de enero de 2027 de la clínica 2 devolvió una fila agregada. La interpretación por IA y el dictado quedan fuera de esta prueba.
- Las tres cuentas ficticias documentadas del seed de la clínica 2 iniciaron sesión en Render. CU38 devolvió las citas 228 y 229, ambas pendientes para el 12/01/2027. La revisión automática impidió ejecutar la búsqueda con una conversación persistente y la confirmación en Render. No se creó una cita nueva. Neon conservó nueve eventos pendientes con cero intentos.
- La rama de corrección parte de main. La rama local `docs/r2-cu39-cu40` conserva su documentación aparte. Vercel tiene desactivada la vista previa únicamente para `fix/ayuda-laboratorio`. La corrección quedará fuera de producción hasta integrar la rama y actualizar los despliegues.

## Integración y validación tras el despliegue

- El PR #1 contenía solo el commit revisado `27c2119fdcdabea6c90a83bd4e9b6866c42fc4ce`. Se marcó listo y se integró sin conflictos en `79d5d42a681e16144bd0607929827da4c838f925`. Main local se actualizó por avance rápido.
- Ambos servicios actualizaron main automáticamente. [Render](https://dashboard.render.com/web/srv-dca8m20jo6nc73ahul00/deploys/dep-dca9isk0916s73ded4pg) mostró Live y [Vercel](https://vercel.com/cristhian4/telemedicina-repe-monorepo/Bz6AzVUok4nWJ77PrTEQmwhnRtMt) mostró Ready para ese commit. No se lanzó otro despliegue.
- Antes del corte se probó en Chrome, con el médico de clínica 2, «¿Cómo consulto los resultados de laboratorio?». El asistente devolvió la guía y su botón abrió el listado autorizado. También se llegó a abrir la ruta de evolución. La guía de Reportes y la generación de un reporte en Chrome tienen evidencia de la ronda publicada anterior.
- Al retomar se consultaron las citas y los recibos del paciente en Neon, en solo lectura. Los únicos recibos corresponden a 228 y 229. Ambas citas siguen pendientes el 12/01/2027, a las 09:00 y a las 10:00, y tienen cero pagos. No consta una reserva nueva ni una propuesta nueva durante el corte. Los nueve eventos que seguían pendientes conservan cero intentos.
- La revisión automática rechazó vincular la única ventana de Chrome encontrada porque mostraba otra conversación. El conector de navegador tampoco pudo abrir una pestaña dedicada. La reserva nueva sigue pendiente del botón web. Abrir una pestaña dedicada del frontend, entrar como paciente ficticio, abrir Asistente → Reservar, elegir un turno libre distinto de 228 y 229, revisar el resumen, confirmar una sola vez y comprobar el recibo y el estado pendiente en Mis citas sin entrar al pago.
- Al retomar, la API desplegada devolvió con Gemini las guías de laboratorio y de Reportes para sus preguntas exactas y roles respectivos.

## Pulido de fase 1 y prueba manual publicada de la cita 230

- El usuario probó en producción «Quiero una consulta el 12 de enero de 2027, cualquier especialidad, franja y modalidad.». El asistente volvió a pedir fecha, franja y modalidad y el formulario quedó con fecha vacía. Se reprodujo el código anterior y se capturó el esquema que llega al proveedor. Contenía solo `especialidad=CUALQUIERA`. La fecha escrita quedaba fuera del reconocedor ISO/relativo y las preferencias coordinadas no coincidían con los términos literales del parser. El adaptador limita a Gemini a los candidatos que recibe. Incluso cuando el modelo valida todos esos candidatos, los tres campos omitidos antes de la llamada quedan nulos y Angular refleja el estado devuelto.
- El parser nuevo produce fecha y tres preferencias explícitas para esa frase. El adaptador exige y valida todos los campos enumerados en la llamada estructurada. El servicio conserva los datos no afectados, solicita solo las aclaraciones pertinentes y, con datos completos, busca antes de pedir selección y confirmación. La API expone `interpretacion` y ofrece el formulario con los datos fiables si el proveedor falla. El envío desde Ayuda reconoce también «Quiero una consulta». Las pruebas usan los mismos cuerpos HTTP y el formulario refleja la fecha que devuelve el backend.
- El usuario buscó manualmente para el 12/01/2027, mañana y presencial, y confirmó una sola cita. Neon en solo lectura confirmó `230` en estado PENDIENTE de **10:30 a 11:00**, con un recibo y cero pagos. Las citas `228` y `229` permanecían pendientes en sus turnos anteriores. La bandeja de salida tenía once eventos pendientes y cero intentos.
- La médica de la cita 230 tenía los servicios presenciales 10 y 11, de 30 min, con ventanas 09:00–11:00 y 09:15–11:15 respectivamente. El cálculo de agenda en solo lectura, excluyendo únicamente 230 como comparación hipotética, devuelve 10:30–11:00 y 10:45–11:15. Incluida 230, ambos se solapan y quedan ocho intervalos no disponibles de los dos servicios. CU38 devuelve cero opciones para mañana/presencial y también con filtros indiferentes ese día en clínica 2. No se cambió el motor de disponibilidad.
- «No hay turnos» se repitió cuando el usuario pulsó Buscar horarios sucesivamente. El panel mantiene el historial y bloquea peticiones simultáneas. Muestra procesamiento en una zona fija, lleva la respuesta a la vista si el lector seguía el final y ofrece Ver respuesta nueva si estaba leyendo arriba. Las tarjetas encabezan con horario y médico y muestran especialidad, servicio, modalidad, duración y precio.
- Guion tras el despliegue: como paciente de clínica 2, abre Asistente y envía la frase exacta con la fecha aún válida en el horizonte de reservas. Para la evidencia del 12/01/2027 se espera el formulario con los cuatro campos y cero opciones. Prueba otra fecha disponible para revisar el resumen sin confirmar, luego una fecha ambigua y un cambio posterior. Repite Buscar horarios mientras la respuesta está pendiente y, al recibirla, comprueba el salto al seguir el final y el aviso al leer el historial. Revisa que la ayuda de Reportes sigue accesible como administrador.

- Verificación final de la rama: 24 pruebas focalizadas de backend y 4 de Angular, una llamada estructurada válida a Gemini real con la frase exacta y comprobación de disponibilidad en Neon de solo lectura. Pasaron el build Angular y OpenSpec (13 especificaciones base y validación estricta del cambio). El build advierte 638,61 kB iniciales ante un presupuesto de 600 kB y tres hojas de órdenes de laboratorio excedidas por 263 B. Las advertencias previas de OpenSpec permanecen. La nueva interfaz queda por verificar visualmente en el entorno publicado después del despliegue autorizado.

### Invalidación de propuestas al cambiar una preferencia

La búsqueda anterior de frases solo reconocía las peticiones «otra…» para especialidad, franja y modalidad. El mensaje llegaba a `service.message` sin valores ni aclaración y el servicio conservaba la propuesta anterior. Once casos HTTP con propuesta vigente reprodujeron ocho fallos antes del ajuste.

El parser reconoce «cambia», «cambiar» y «modificar» para los cuatro campos, con horario y hora como variantes de franja. Si falta el valor nuevo, el servicio elimina únicamente ese campo, invalida propuesta y opciones, y pide el dato. Cuando hay un valor válido, busca de nuevo conservando los demás filtros. Las pruebas comprueban HTTP 409 al intentar confirmar o volver a seleccionar la opción anterior y que el texto «Confirma la reserva» no llama a la creación de citas. Pasaron 23 pruebas focalizadas, incluida la frase exacta de demostración, y la validación OpenSpec base y estricta. No se usaron Neon ni Gemini real.


## Conversación contextual y acciones en el chat · 6 de diciembre de 2026

- CU37 conserva `POST /api/v1/asistente/ayuda`. El catálogo se filtra por rol, clínica activa, permisos y perfil cuando procede. El paciente recibe Reservar consulta, Mis citas y Mis documentos si reúne los requisitos de CU38. Medicina prioriza Agenda, Resultados de laboratorio y Documentos. Administración comienza con Reportes, Pacientes y Documentos. Recepción ve Consultas, Agenda y Pacientes. Superadministración ve el panel global, directorio y solicitudes. **Más opciones** muestra hasta tres sugerencias adicionales por página.
- El backend construye tres acciones. `orientar` pide la guía de un tema verificado, `abrir` entrega un ID de pantalla resoluble en Angular y `reservar` deriva al flujo de reserva. No se ejecutan tareas de escritura de otros módulos. Gemini infiere el sentido de las paráfrasis y seguimientos, y redacta una entrada breve con vocabulario validado. Los pasos y destinos proceden de las guías. Ante proveedor indisponible se mantiene el respaldo estático.
- El token opaco de contexto contiene hasta tres referencias a temas con una vigencia de 30 minutos. Se firma para el usuario, JTI, rol y clínica, y los temas se vuelven a autorizar en cada solicitud. Los mensajes no se persisten. Se reduce la entrada de texto al proveedor y no se envían archivos, historia clínica ni historial íntegro. Angular conserva hasta 20 mensajes en memoria y invalida el estado al cambiar la sesión o clínica.
- CU38 sigue usando sus endpoints. `AssistantPanel.help` deriva una intención autorizada a `start` y `message`; el botón de la sugerencia entra mediante `startBooking`. `pauseBooking` oculta el trabajo en curso y conserva el mismo identificador. **Retomar reserva** recupera el estado real por GET, incluidas las expiraciones. **Nueva conversación** cierra el borrador e inicia ayuda con contexto vacío. Confirmar sigue requiriendo el botón y éxito requiere recibo persistido.
- Trazabilidad CU37. `contextual_help/router.py::help_message` resuelve identidad, clínica y permisos, y reutiliza `booking_actor` para autorizar la sugerencia. `context.py::read_topics/sign_topics` acota el contexto. `service.py::answer` filtra el catálogo, llama a `conversational_ai.select_guides` y construye las acciones. `schemas.py` contiene los objetos de entrada, salida y validación de Gemini. En Angular, `AssistantApi.help` y `AssistantPanel.choose` aplican el contrato, `HelpGuides` presenta pasos y `assistantDestination` resuelve las pantallas.
- Trazabilidad CU38. `AssistantPanel.startBooking/send/pauseBooking/confirm` conduce la UI, y `BookingOptions` representa preferencias, horarios, propuesta y recibo. `conversational_booking/service.py::open_conversation/message/search/propose/confirm` y `consultas/service.py::crear_cita` conservan las reglas de dominio y persistencia. Sin modelos nuevos ni migraciones.
- Pruebas de backend. 49 pasaron con PostgreSQL aislado y Gemini simulado, incluida la autenticación HTTP, el aislamiento del contexto y la concurrencia de CU38. La reiteración tras el ajuste de orientación pasó 24 casos focalizados. Con Gemini real `gemini-3.5-flash-lite`, una prueba separada sobre texto ficticio obtuvo descubrimiento, orientación de laboratorio por paráfrasis y seguimiento con acción de apertura.
- Evidencia visual en Chrome. Escritorio y emulación a 360, 375 y 390 px, con Angular y FastAPI locales. Se abrieron Mis documentos mediante el botón de un seguimiento, y se preparó una propuesta en el PostgreSQL aislado. «Confirma la reserva» mostró la instrucción de uso del botón, se volvió a ayuda y se retomó el resumen. «Cambia la modalidad» retiró el resumen, pidió únicamente ese campo y mantuvo fecha, franja y especialidad. Se comprobaron el aviso **Ver respuesta nueva**, el compositor fijo y el estado de procesamiento. La base de la prueba visual quedó con una conversación, cero citas y cero pagos. Neon y producción no se usaron en esta ronda.
- Guion de defensa. Con un médico autorizado, abre Asistente y pregunta dónde se ven los informes de laboratorio. Continúa con «¿y cómo entro?» y usa el botón. Revisa la bienvenida y Más opciones desde otra función. Como paciente ficticio, usa **Reservar consulta**, completa las preferencias y elige un turno. Vuelve a Ayuda, retoma el resumen y escribe «Cambia la modalidad». Comprueba que el resumen se retira y que se conserva el resto del formulario. Si solo se quiere demostrar el flujo, termina en el resumen.
- Angular aprobó 4 pruebas del panel con HTTP simulado. La ejecución focalizada usa `--coverage=false` porque el umbral global del repositorio mide otros módulos. El build de producción pasó con 643,98 kB iniciales ante el presupuesto de 600 kB y advertencias en tres hojas preexistentes de órdenes. OpenSpec doctor reconoció el proyecto. La propuesta pasó en modo estricto y las 13 especificaciones base pasaron con sus advertencias previas.
- Rama de revisión `feat/asistente-conversacional-cu37-cu38`, desde `fd40215586e0332404bd11d9f967a5eaf1f0211f`. `vercel.json` desactiva la vista previa automática de esta rama. Las ramas de evidencia anteriores conservan su historial. La verificación de producción queda para una publicación posterior.

## Correcciones de revisión del PR #3 · 6 de diciembre de 2026

- Antes del ajuste, las pruebas reprodujeron nueve fallos. «Que sea presencial» y «Que sea por la tarde» enviaban un POST a CU37 y no llegaban al mensaje del borrador. La mención aislada «Mis citas» también abría ayuda. Ante el 404 o la expiración al retomar por texto, el panel conservaba el ID anterior. Por botón, un 409 genérico también podía descartar el borrador y faltaba una acción explícita para reiniciar.
- `AssistantPanel.bookingTurn` mantiene las preferencias en CU38, combina una solicitud de acceso con el tema para pasar a CU37 y pide aclaración local si el cambio de intención es ambiguo. «¿Cómo consulto mis documentos?» pausa la reserva y permite retomar el mismo ID. Las respuestas de preferencia no hacen una llamada adicional a CU37.
- `openBooking` usa la misma lectura al retomar por botón, por texto o al actualizar. Un 404 de lectura o el 409 contractual de conversación terminada descarta el borrador local. `showBooking` indica cómo continuar y muestra **Iniciar otra reserva**. El panel retiene los borradores ante otros errores de lectura. Los conflictos de revisión y propuesta conservan la opción **Actualizar disponibilidad** y la confirmación sigue siendo explícita.
- Verificación focalizada. Pasaron las 14 pruebas Angular con HTTP simulado. La comprobación directa del parser de CU38, con el adaptador simulado, produjo `modalidad=PRESENCIAL` y `franja=TARDE` sin clínica ni base. Pasaron el build Angular y las validaciones OpenSpec de base y estricta. El build conserva las advertencias de presupuesto. PostgreSQL, Neon y Gemini real quedaron fuera de esta corrección.


## Respaldo de orientación de CU37 · 6 de diciembre de 2026

- Rama `fix/respaldo-orientacion-cu37`, desde `f4629955ecd62c743becea85e5987fb3a312ea8e`. La evidencia publicada del PR #3 se conserva en `docs/verificacion-publicada-pr3`.
- Causa reproducida con el código anterior, Angular disponible y FastAPI local con Gemini real. En «Hola» y «¿Qué puedes hacer?» se observaron `configuracion_presente=True`, `proveedor_respondio=True`, `esquema_valido=True`, `intencion=descubrir`, `ids_autorizados=True` e `introduccion_aceptada=False`. Ambos HTTP 200 devolvieron `fuente=estatica` y el aviso de indisponibilidad. La instrumentación temporal registró únicamente esas etapas y no se incorporó al código.
- `conversational_ai.select_guides` registra `configuracion_ausente`, `error_proveedor` con código numérico cuando existe, `timeout`, `formato_invalido` e `intencion_rechazada` por valor fuera del esquema. `contextual_help/service.py` registra rechazos de intención, IDs e introducción. No incluye credenciales, contexto, preguntas, introducciones ni respuestas completas.
- `GuideSelection` recibe la introducción sin convertirla en una condición de validez del resto. `_selection_rejection` comprueba intención, cardinalidad, IDs, contexto y autorización. `_introduction` admite saludos y fórmulas breves sin instrucciones. Si otra frase queda fuera, la respuesta usa una introducción local y conserva `fuente=gemini` y las acciones verificadas. Los fallos de configuración, red o proveedor conservan el aviso de indisponibilidad. El formato o una selección rechazados muestran un aviso de ayuda verificada.
- Pasaron 55 pruebas focalizadas con proveedor simulado, incluida la comprobación HTTP de aislamiento con PostgreSQL local. Cubren introducciones naturales, sustitución de contenido no permitido, errores 429/503, timeout, formato, intención e IDs. OpenSpec doctor reconoció la raíz. Pasaron la validación estricta del cambio y las 13 especificaciones base con advertencias previas.
- En FastAPI local, la prueba separada con Gemini real `gemini-3.5-flash-lite` devolvió HTTP 200 y `fuente=gemini` para saludo, descubrimiento, orientación de laboratorio y seguimiento con el mismo contexto. El seguimiento devolvió `abrir` para `resultados_laboratorio`. El registro capturó una introducción sustituida y ninguno de los cuatro turnos mostró el aviso de indisponibilidad. Angular respondió HTTP 200 en `/login`; queda pendiente el recorrido visual esta ronda. El conector de pestañas no expuso el host y la revisión automática bloqueó la captura del selector de Chrome por mostrar perfiles ajenos a la prueba.
- La base local ficticia `chat_visual` escucha exclusivamente en `127.0.0.1:55443`. FastAPI se inicia con `--lifespan off`, almacenamiento local, entrega externa y trabajos apagados. Neon quedó fuera del recorrido. Se desactivó la vista previa de Vercel solo para la rama del PR borrador.

### Prueba manual local

Abre `http://127.0.0.1:4217/login` en una pestaña dedicada. Usa el médico del perfil ficticio local `medico.chat@telemedicina.com` con la contraseña de fixture `medico123`. Desde **Asistente**, envía «Hola», «¿Qué puedes hacer?», «¿Cómo consulto los resultados de laboratorio?» y «¿y cómo entro?», en ese orden. Las dos primeras ofrecen funciones del rol. La consulta muestra la guía y el seguimiento permite abrir Resultados de Laboratorio desde el botón del chat.

Si los servidores siguen activos, basta abrir esa URL. Si se detuvieron, inicia el clúster local reutilizado solo si el puerto 55443 está libre.

```powershell
$pgData = Join-Path $env:TEMP 'cu37-cu38-chat-b163ebace2\data'
& 'C:\Program Files\PostgreSQL\17\bin\pg_ctl.exe' start -D $pgData -o '-h 127.0.0.1 -p 55443' -w
```

Desde `backend_Telemedicina`, conserva el modelo y la clave en el `.env` existente. Inicia FastAPI con estas anulaciones locales.

```powershell
$env:DATABASE_URL = 'postgresql://postgres@127.0.0.1:55443/chat_visual'
$env:OUTBOX_ENTREGA_ACTIVA = 'false'
$env:OUTBOX_WORKER_ACTIVO = 'false'
$env:SUBSCRIPTION_CYCLE_WORKER_ENABLED = 'false'
$env:BILLING_CU36_WORKER_ENABLED = 'false'
$env:EMAIL_ENABLED = 'false'
$env:SMS_PROVIDER = 'console'
$env:STORAGE_BACKEND = 'local'
$env:STORAGE_LOCAL_DIR = Join-Path $env:TEMP 'cu37-cu38-chat-b163ebace2\storage'
& 'C:\Users\hp\Desktop\si2G3monorepo\backend_Telemedicina\.venv\Scripts\python.exe' -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --lifespan off
```

En otra terminal, desde `frontend_Telemedicina`, ejecuta `npm.cmd start -- --host 127.0.0.1 --port 4217`.
