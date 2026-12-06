## Why

La ayuda actual depende de coincidencias literales y cada pregunta se trata por separado. El panel comparte la entrada de ayuda y reserva, pero pierde el recorrido al cambiar de modo.

## What Changes

- Orientación breve con Gemini, guías verificadas, contexto acotado y respaldo estático.
- Descubrimiento paginado y acciones de explicación, navegación o entrada a reservas según permisos.
- Panel conversacional accesible con un borrador CU38 que se puede retomar al volver de ayuda.

## Capabilities

### Modified Capabilities

- `contextual-help`
- `conversational-booking`

## Impact

Cambia el contrato aditivo de CU37 y el panel web. CU38 conserva sus endpoints, reglas, persistencia y confirmación explícita. No requiere migraciones. El procesamiento de laboratorio, el asistente de tratamiento y Flutter quedan fuera del cambio.
