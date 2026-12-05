## Why

Varias entradas del portal pierden el panel o no se muestran al rol autorizado. CU25 permite indicar un paciente ajeno y verifica solo la coincidencia exacta de la hora de inicio. La disponibilidad debe coincidir con la agenda y proteger la reserva concurrente.

## What Changes

- Integrar reportes y recorridos de gestión en el panel, conservando enlaces previos.
- Comprobar la titularidad y el rol efectivo al reservar o modificar citas.
- Compartir la comprobación de intervalos con la lista de espera y validar los turnos de CU25 con la agenda de la entidad.

## Capabilities

### New Capabilities

- `role-panel-navigation`
- `appointment-booking-integrity`

## Impact

Angular y rutas de citas FastAPI. El contrato JSON es compatible con Flutter. Se conservan las operaciones existentes de reportes y el aislamiento de datos por clínica.
