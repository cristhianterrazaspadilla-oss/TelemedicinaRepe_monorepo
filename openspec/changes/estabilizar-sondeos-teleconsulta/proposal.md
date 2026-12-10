## Why

Los sondeos web de la sala CU15 pueden solaparse cuando la red demora. La pantalla del paciente muestra el mismo error para fallos de acceso de distinta naturaleza. Se desconoce la respuesta histórica de las 00:24.

## What Changes

- Serializar y cancelar los sondeos recurrentes por cita, con plazo y retroceso acotados.
- Acotar la comprobación del paciente, identificar los fallos HTTP y permitir reintentar fallos temporales.
- Conservar contratos HTTP, permisos, horarios, señalización y CU41.

## Capabilities

- Modified: teleconsulta-chat

## Impact

Angular y la documentación del contrato de teleconsulta.
