## Why

CU37 descarta una orientación válida cuando la introducción usa una palabra ajena al vocabulario fijo. El aviso genérico dificulta distinguir ese descarte de un fallo real del proveedor.

## What Changes

- Validar intención y guías de manera independiente de la introducción.
- Admitir fórmulas breves de saludo y orientación. Sustituir la introducción si contiene información o instrucciones ajenas a ese propósito.
- Registrar motivos técnicos para configuración, timeout, error de proveedor, formato, intención, guías e introducción.

## Capabilities

### Modified Capabilities

- `contextual-help`

## Impact

Afecta solo a la selección y presentación de ayuda de CU37. El contrato HTTP, el modelo de Gemini, las rutas de navegación y los flujos de reserva y laboratorio conservan su interfaz. No requiere migraciones.
