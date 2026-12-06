# CU38 — Reserva conversacional

Base `/api/v1/asistente/reservas`. Bearer con JTI y clínica obtenida del contexto autenticado. Solo el paciente titular. El cuerpo nunca acepta un ID de paciente, clínica, médico o servicio impuesto por el cliente.

| Método y ruta | Entrada | Resultado |
|---|---|---|
| POST base | Sin cuerpo | Conversación con ID y preferencias vacías. Invalida la anterior de la sesión. |
| GET /{id} | ID de conversación | Estado, opciones, propuesta vigente y recibo cuando existe. |
| DELETE /{id} | ID de conversación | Cierre de la conversación y propuesta. |
| POST /{id}/mensaje | `mensaje` hasta 500 y `revision` | Recoge preferencias reconocidas o solicita aclaración. |
| POST /{id}/buscar | `revision` y `preferencias` | Revalida selección manual o refresca turnos. |
| POST /{id}/propuesta | `revision`, `opcion_id` | Copia exacta de la opción con UUID y vencimiento. |
| POST /{id}/confirmar | `propuesta_id` | Confirma explícitamente y devuelve el recibo persistido. |

`preferencias` tiene `especialidad` por nombre del catálogo o `CUALQUIERA`, `fecha` en ISO, `franja` en `MANANA|TARDE|CUALQUIERA` y `modalidad` en `PRESENCIAL|TELECONSULTA|CUALQUIERA`. Se admiten hoy, mañana y pasado mañana en conversación. Los turnos abarcan hasta 90 días en la zona configurada. Cada opción incluye UUID, fecha, hora de inicio y fin, zona, médico, especialidad, nombre del servicio, modalidad y precio en BOB. El estado de conversación es RECOPILANDO, OPCIONES, PROPUESTA o REGISTRADA. El recibo contiene el estado de la cita a su creación, PENDIENTE. El pago tiene su propio recorrido. La respuesta incluye `revision`, `preferencias`, `especialidades`, `opciones`, `propuesta`, `resultado` y `mensaje`.

La conversación permanece activa 30 minutos y la propuesta 5 minutos. El cambio de preferencias invalida la propuesta. La propuesta no ocupa el turno. El recibo se conserva al menos 24 horas en la sesión original y guarda ID de cita y estado al confirmar. Se eliminan conversaciones expiradas de ese usuario al iniciar otra. No se guardan mensajes en el servidor.

Devuelve 404 ante ID ajeno al usuario, clínica o JTI. Devuelve 409 ante revisión obsoleta, expiración, cambio de condiciones o solapamiento. Tras un conflicto, el cliente vuelve a buscar. La cita y el recibo se guardan juntos, y el mismo ID de propuesta recupera el resultado guardado. La cita nace pendiente. No se cobra ni se crea un pago.

Gemini recibe vocabulario permitido y puede devolver una sola llamada a la herramienta de preferencias. La aplicación valida los argumentos y ejecuta la búsqueda con CU06 y la agenda con CU25. No se permite ejecución automática de herramientas del SDK, confirmación por chat, SQL ni URLs del proveedor. La selección manual funciona si falta el proveedor, si la respuesta es inválida o si agota el tiempo. Parámetros `GEMINI_API_KEY`, `AI_HELP_MODEL`, `AI_BOOKING_MODEL` y `AI_BOOKING_TIMEZONE`. Presupuesto de red 12 s por llamada, un intento por acción y sin reintentos automáticos.

## Interpretación conversacional

Se admiten fechas ISO, relativas y en español con día, mes y año. `CUALQUIERA` representa una preferencia explícita y se acepta para varios campos coordinados (por ejemplo «cualquier especialidad, franja y modalidad»). Se conservan otros campos cuando el usuario cambia o debe aclarar uno. Las fechas sin año o con notación de barras se solicitan explícitamente. Si todos los campos son válidos se busca disponibilidad sin confirmar ninguna cita.

La respuesta de mensaje puede incluir `interpretacion` con valores `validada`, `respaldo` o `aclaracion`. `respaldo` indica que Gemini no pudo validar el conjunto reconocido y que el formulario conserva los datos fiables. Solo se solicitan los campos pendientes. `aclaracion` indica que el usuario debe resolver un dato específico antes de buscar. En búsquedas manuales y otras acciones el campo es nulo.

Una intención explícita de cambiar fecha, especialidad, franja u horario, o modalidad invalida la propuesta y las opciones anteriores, aunque el mensaje omita el nuevo valor. Se conserva el resto de las preferencias. Cuando falta el nuevo valor, se limpia el campo solicitado y se pide únicamente su reemplazo. Si el valor es válido, se vuelve a buscar con los demás filtros conservados. Confirmar el identificador de la propuesta anterior devuelve 409.

## Transición desde y hacia CU37

El paciente que cumple `booking_actor` puede iniciar CU38 a partir de una solicitud natural identificada por CU37 o una acción autorizada `reservar_consulta`. La interfaz conserva el flujo existente y envía las preferencias a `/reservas/{id}/mensaje`. Volver a ayuda oculta las opciones y el resumen, informa cómo retomar la misma conversación y conserva su vigencia en el servidor. Al retomar se recupera su estado. **Nueva conversación** y el cambio de sesión o clínica descartan el contexto local. El texto «Confirma la reserva» nunca invoca `/confirmar`. El recibo persistido es la única evidencia de éxito.

Una respuesta de preferencia dentro de una reserva sigue en CU38. La interfaz pasa a CU37 al reconocer una solicitud clara de ayuda o de consulta de otra función. Si el mensaje solo menciona un tema y el cambio de intención es incierto, pide aclaración sin consultar al proveedor ni descartar el borrador.

Al retomar por botón o texto, `GET /{id}` puede indicar que la conversación dejó de estar disponible mediante HTTP 404 o HTTP 409 con `detail` «La conversación terminó. Inicia otra para reservar.». En esos casos el cliente descarta el ID y ofrece iniciar otra reserva. Una revisión obsoleta o un conflicto de propuesta sigue el recorrido de actualización de disponibilidad. La recuperación no crea otra conversación hasta que el usuario lo solicita y nunca confirma una cita.
