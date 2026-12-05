## Decisiones

- CU37 vive en `communications/contextual_help`. Gemini selecciona IDs de guías permitidas. El servidor renderiza sus pasos y destinos estáticos. El proveedor recibe términos reconocidos y metadatos de guías, nunca el historial clínico ni la identidad.
- CU38 vive en `appointments/conversational_booking`. La herramienta declarada a Gemini propone preferencias dentro de listas cerradas de valores reconocidos. La aplicación valida sus argumentos y consulta los servicios existentes. Las mutaciones se ejecutan exclusivamente en endpoints autenticados y con acciones explícitas.
- La configuración `AI_BOOKING_TIMEZONE` adopta `America/La_Paz` para el despliegue actual. La clínica carece de campo de zona. Se interpretan fecha ISO, hoy, mañana y pasado mañana, mostrando la fecha y zona antes de confirmar.
- La sesión síncrona, `id_clinica` BIGINT y el bloqueo PostgreSQL CU25 permiten guardar la cita y su recibo de confirmación en una sola transacción. No se altera el contrato de CU25.
- La conversación se acota al usuario, clínica y JTI. Una nueva conversación invalida la anterior en la sesión. Se conserva un recibo durante 24 horas dentro de la sesión y clínica. El historial visible vive en memoria en Angular y se borra al cerrar sesión o cambiar clínica.
- Los precios y datos mostrados se revalidan desde el catálogo bajo el bloqueo del servicio antes de crear la cita. La confirmación puede recuperar el recibo ante reintento sin procesar un pago.
