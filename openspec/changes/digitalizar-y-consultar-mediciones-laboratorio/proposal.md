## Why

Los informes de CU11 se consultan como documentos. El personal médico necesita validar sus mediciones y comparar resultados del mismo paciente a lo largo del tiempo.

## What Changes

- CU39 conserva un borrador verificable generado a partir del archivo de CU11 y permite confirmar o rectificar mediciones con trazabilidad.
- CU40 consulta las versiones vigentes, agrupa los datos comparables y ofrece gráfica, tabla y acceso al documento autorizado.

## Capabilities

### New Capabilities

- `laboratory-measurements`
- `laboratory-evolution`

## Impact

FastAPI, Angular y dos tablas aditivas en PostgreSQL. Se reutilizan los pacientes, resultados, permisos y archivos clínicos de CU11 y CU12.
