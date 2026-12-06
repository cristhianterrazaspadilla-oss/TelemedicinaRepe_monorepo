## Why

El asistente pierde la fecha escrita en español y dos preferencias explícitas de la frase demostrada. El historial y la presentación dificultan encontrar la respuesta y comparar las alternativas.

## What Changes

- Interpretar fechas escritas y preferencias coordinadas, preservando campos no afectados y la confirmación explícita.
- Mostrar acuses de procesamiento y respuestas de chat sin desplazar al lector del historial.
- Presentar por separado la hora y los datos del médico y del servicio.
- Integrar visualmente la evolución en el panel clínico, preservando datos, cálculos y acceso al informe.

## Capabilities

### Modified Capabilities

- `conversational-booking`: interpretación y estados de interfaz.
- `laboratory-evolution`: presentación dentro del panel.

## Impact

Parser y contrato de CU38, panel compartido con CU37 y plantilla de CU40. Sin cambios al cálculo de disponibilidad, persistencia de citas, CU39 ni Flutter.
