# Datos de defensa CU37–CU41

La carga utiliza dos clínicas ficticias dedicadas. Cinco pacientes pertenecen a la clínica de demostración. Un sexto paciente de la clínica de aislamiento sirve para comprobar denegaciones. Hay dos médicos, una cuenta de administración de clínica y una de recepción. Cada perfil ficticio tiene un identificador distinto. La carga no utiliza datos históricos como plantilla.

## Preparación y ejecución

1. Usar la versión integrada que contiene CU41. Revisar el destino con el procedimiento de [entrega](entrega-cu37-cu41.md), conservar el respaldo y verificar `cu41_transcripcion_035`.
2. Para Neon, cargar en el entorno privado la conexión **directa** con `sslmode=verify-full` y la CA de confianza. Configurar el R2 ya asignado a la base. Comparar proyecto, rama y base con la copia autorizada. El script contrasta la huella SHA-256 del texto UTF-8 `base:tenant:timeline`, en ese orden y sin salto final. Se pueden consultar los componentes en una conexión ya verificada con:
   ```sql
   SELECT current_database(), current_setting('neon.tenant_id', true),
          current_setting('neon.timeline_id', true);
   ```
3. Inyectar las contraseñas de demostración en `DEFENSA_PASSWORD_PACIENTE`, `DEFENSA_PASSWORD_MEDICO`, `DEFENSA_PASSWORD_ADMIN` y `DEFENSA_PASSWORD_RECEPCION`. Usar la configuración privada del operador. Mantener `OUTBOX_ENTREGA_ACTIVA=false`, `OUTBOX_WORKER_ACTIVO=false`, `SUBSCRIPTION_CYCLE_WORKER_ENABLED=false`, `BILLING_CU36_WORKER_ENABLED=false`, `EMAIL_ENABLED=false` y `SMS_PROVIDER=console`.
4. Ejecutar desde `backend_Telemedicina`. Sustituir la fecha por el día de la práctica en America/La_Paz. La carga inicial usa una única fecha para las cinco citas.
   ```powershell
   python -m scripts.seed_cu37_cu41_defensa --fecha 2026-12-09 --huella-neon $env:DEFENSA_NEON_FINGERPRINT --muestras "$env:LOCALAPPDATA\TelemedicinaRepe\Defensa-CU37-CU41\Informes"
   ```
   Para PostgreSQL aislado en loopback, usar una base con prefijo `cu41_defensa_`, aplicar la misma revisión, usar almacenamiento local separado y omitir `--huella-neon`. El script impide cruzar un destino local con almacenamiento remoto.
5. Revisar el informe de resultados del comando. Una repetición para la misma fecha conserva cuentas, solicitudes, resultados, originales y citas. Los PDF de las series usan claves deterministas con escritura condicional y se descargan para verificar su contenido. Un corte entre el archivo y el resultado se reanuda usando la misma clave. Un conflicto de identidad, permisos requeridos o contenido se informa sin reemplazar el registro.
6. Para una fecha posterior, ejecutar con `--solo-citas`. Este modo revisa la estructura existente en una transacción de solo lectura y crea únicamente las citas nuevas. Comprueba la agenda del profesional y del paciente para no solapar ventanas. Mantiene el historial. No altera los límites de acceso ni anticipa consentimientos.
   ```powershell
   python -m scripts.seed_cu37_cu41_defensa --fecha AAAA-MM-DD --huella-neon $env:DEFENSA_NEON_FINGERPRINT --solo-citas
   ```

## Guion de la defensa

| CU | Cuenta | Pasos y resultado esperado |
|---|---|---|
| CU37 | Paciente, recepción y administrador | Preguntar «¿Qué significa estar en lista de espera?» y después «¿Tengo solicitudes en lista de espera?». La primera explica la función y la segunda devuelve las solicitudes propias, con una activa y una retirada. Preguntar «¿Cómo genero un reporte?» como recepción y como administrador. Solo el administrador recibe el destino autorizado. Probar con el paciente de otra clínica y confirmar que su lista está vacía. |
| CU38 | Cualquiera de los cinco pacientes | «Quiero una consulta presencial por la mañana de Medicina familiar ficticia CU41 el día de la demostración». Seleccionar un turno libre, revisar precio y fecha. Escribir «Confirmar reserva» conserva la propuesta. El botón crea una sola cita pendiente y muestra su identificador. No iniciar el pago. Si varias personas hacen el recorrido, elegir turnos distintos. |
| CU39 | Médico | Cargar el PDF nuevo `cu39-nuevo-…pdf` de la carpeta de muestras o fotografiarlo y revisar la vista previa. Crear un nuevo resultado manual y extraer. Revisar identidad, valores y unidades, corregir si es necesario y confirmar. El resultado nuevo no se precarga porque el formulario exige un archivo fuente. Las muestras se entregan separadas de los quince originales de evolución. |
| CU40 | Médico | Abrir la evolución de glucosa del paciente. Antes de confirmar datos nuevos deben existir tres puntos comparables en mg/dL, en las fechas 18/11, 25/11 y 02/12 de 2026. Comparar tabla y gráfica y abrir un original. Repetir tras confirmar la muestra nueva. |
| CU41 | Médico y paciente de la cita, con dos dispositivos | Entrar en la ventana de la cita confirmada. El médico inicia y el paciente se une. Primero comprobar que pueden hablar aunque no acepten transcribir. Después ambos aceptan, alternan frases y uno retira el consentimiento. La llamada debe continuar. Finalizar, revisar que las voces se atribuyeron correctamente, generar y corregir el resumen y publicarlo con la confirmación médica. El paciente consulta el resumen solo después de la confirmación. |

Las mediciones iniciales están identificadas en el resultado como precarga ficticia. Se registran mediante la validación de confirmación existente y conservan su origen en el informe. El esquema exige un trabajo padre y al menos un intento. Ese registro incluye la procedencia `FIXTURE_MANUAL_CU41`. La carga no llama a Gemini ni Groq ni acredita una extracción. Las citas se crean como confirmadas por recepción con la lógica de agenda existente. La carga no crea pagos, salas, consentimientos, transcripciones, resúmenes ni eventos de notificación.

Las variables de ejecución de Render y Vercel y los requisitos de ICE, STUN y TURN se mantienen en la [guía de entrega](entrega-cu37-cu41.md).
