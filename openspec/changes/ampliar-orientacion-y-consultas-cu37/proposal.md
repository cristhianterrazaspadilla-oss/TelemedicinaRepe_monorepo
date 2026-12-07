## Why

La ayuda explica un repertorio parcial y obliga a salir del chat para ver datos básicos. El proyecto necesita orientación según pantalla y consultas breves con el mismo alcance que sus listados.

## What Changes

- Ampliar el inventario autorizado, explicar la pantalla y comparar funciones relacionadas.
- Mostrar citas, agenda diaria, documentos recientes y lista de espera con operaciones cerradas y de lectura.
- Conservar tema, filtros y posición de lectura en el contexto firmado. Reutilizar el flujo CU38 con confirmación por botón.

## Capabilities

### Modified Capabilities

- `contextual-help`: orientación por pantalla y consultas autorizadas.

## Impact

FastAPI CU37 con servicios de citas, documentos y lista de espera. Angular muestra el contexto de respuesta, tarjetas y navegación. No se necesita migración.
