# Continuidad CU39 y CU40

## Diseño y alcance

- FastAPI y Angular sobre los resultados, pacientes, permisos y archivos de CU11/CU12. CU39 vive en `medical_records/laboratory_measurements` y CU40 en `medical_records/laboratory_evolution`.
- La propuesta y los criterios están en `openspec/changes/digitalizar-y-consultar-mediciones-laboratorio/`. Los contratos están en `openspec/contracts/mediciones-laboratorio.md` y `evolucion-laboratorio.md`.
- Se conserva la sesión síncrona de CU11 para compartir el bloqueo sobre el resultado, junto con el contexto de clínica BIGINT.
- Gemini Developer API usa `google-genai` y lee `GEMINI_API_KEY` y `AI_LAB_EXTRACTION_MODEL` solo en el backend. Se verificó y utilizó `gemini-3.5-flash-lite` con PDF, imágenes y JSON estructurado. La demostración usó exclusivamente informes ficticios. [Documentación oficial del modelo](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite)
- Catálogo inicial de glucosa, hemoglobina, creatinina, leucocitos, plaquetas y nitritos. PDF, JPG o PNG impresos y legibles de hasta 8 MiB, cinco páginas PDF, 20 megapíxeles por imagen y 100 filas por informe. El archivo se procesa en memoria y el original permanece en el almacenamiento autorizado de CU11. El proveedor tiene un plazo de 25 segundos, con hasta tres intentos solicitados por el médico y recuperación de trabajos interrumpidos al vencer el plazo de 90 segundos.
- Actor inicial de ambos CU: médico activo en una clínica activa, con `lab_results:read` y `documents:read:lab_results`. Extraer, guardar el borrador, verificar identidad, confirmar y rectificar requieren también `lab_results:review`. CU40 filtra por clínica y paciente y devuelve las últimas 500 mediciones cuando el período supera ese límite.

## Avance

- Implementados trabajo persistente, extracción con Gemini, revisión e identidad, confirmación, rectificación y consulta de series. Angular integra el panel en el detalle CU11 y la vista con Chart.js desde el expediente.
- Migración `cu39_lab_mediciones_034` validada mediante subida, bajada y reaplicación en PostgreSQL 17 aislado. Añade `laboratorio_trabajos_extraccion` y `laboratorio_mediciones`, sus claves foráneas, el índice por clínica y resultado y la unicidad parcial de la versión vigente. Aplicada a `neondb` tras autorización y verificación del host. Las citas 228 y 229 siguen pendientes y los nueve eventos de notificación tienen cero intentos.
- OpenSpec en modo estricto pasó. Las dos pruebas de backend pasaron con FastAPI y PostgreSQL aislado. Usaron Gemini simulado e incluyeron concurrencia, identidad, rectificación, anulación, acceso al archivo y PDF protegido. Build Angular pasó con advertencia de presupuesto inicial. Las copias correspondientes se sincronizaron con SDD.
- Gemini real devolvió cuatro filas válidas en PDF, JPG y PNG ficticios con `gemini-3.5-flash-lite`. Se separó el esquema de transporte simplificado de las validaciones completas de Pydantic para respetar el límite de complejidad del proveedor. Los dos PDF se renderizaron y verificaron visualmente.
- Los informes se generan con `backend_Telemedicina/scripts/cu39_cu40_demo_reports.py` y contienen glucosa exacta 87/93 mg/dL, creatinina con operador `<5`, nitritos `Negativo` y hemoglobina en `unidad X` (unidad desconocida).

## Demostración real y reanudación del 5 de diciembre de 2026

- Antes del corte, el resultado de octubre se preparó como referencia mediante la API real. Su primer intento falló por la complejidad del esquema de Gemini. El segundo intento, con el esquema de transporte ajustado, dejó un borrador válido que se revisó y confirmó. Se añadió `db.flush()` en `confirm` y `rectify` al reproducir en producción local una respuesta inmediata vacía con `autoflush=False`, pese a haberse persistido las cuatro filas.
- También antes del corte, en Chrome se abrió el resultado de noviembre, se pulsó **Extraer mediciones** y la API aceptó una sola extracción con `202`. La evolución excluyó el borrador. Al volver al detalle reaparecieron las cuatro filas sin extraer de nuevo. Se cotejaron contra el PDF del resultado, se guardó la revisión y se confirmó desde Angular. El detalle mostró cuatro mediciones vigentes de versión 1 y autor `16`.
- Al retomar, una consulta de solo lectura a `neondb` verificó la revisión `cu39_lab_mediciones_034`, los dos trabajos `CONFIRMADO`, cuatro filas vigentes por informe y ninguna versión adicional. Las citas `228` y `229` conservaron `PENDIENTE` a las `09:00` y `10:00` respectivamente. La bandeja de salida conservó nueve eventos `PENDIENTE` con cero intentos. No se reaplicó la migración ni se repitieron cargas, extracciones o confirmaciones.
- En Chrome, la gráfica y la tabla de glucosa mostraron **87 mg/dL el 12/10/2026** y **93 mg/dL el 16/11/2026**, con una diferencia de **6 mg/dL**. Se pulsó el punto de noviembre en la gráfica, se siguió **Abrir informe fuente** al resultado `3` y **Ver archivo** abrió `cu39-ficticio-2026-11-16.pdf`. El visor mostró la fecha impresa `2026-11-16` y glucosa `93 mg/dL`. La API local devolvió `200` en evolución, detalle, mediciones y archivo. Con esto se completó el recorrido web de extremo a extremo con Angular, FastAPI, la copia de Neon y Gemini real.
- Pruebas previas con evidencia: migración aislada ascendente, descendente y ascendente en PostgreSQL 17, OpenSpec `doctor`, 13 specs base válidas con 19 advertencias de contratos anteriores, validación estricta del cambio, build Angular de producción y 10 pruebas del detalle CU11. El build informó 635,43 kB iniciales ante un presupuesto de 600 kB.
- Pruebas al retomar: `pytest tests/test_cu39_cu40_mediciones.py -q --tb=line` dio **2 aprobadas** en PostgreSQL aislado, FastAPI real y Gemini simulado. El caso de integración reproduce `autoflush=False` y verifica respuesta de confirmación, concurrencia, reintento idempotente, discrepancia de identidad, denegación por rol y por otra clínica, exclusión del borrador, operador, cualitativo, unidad desconocida, separación `mg/dL` y `mmol/L`, rectificación con el histórico, archivo fuente y exclusión tras anular. El otro caso verifica PDF protegido. La advertencia corresponde a una API obsoleta en AnyIO/pytest. Las rectificaciones y anulaciones de prueba ocurrieron en PostgreSQL aislado.
- Tras cerrar las tareas, `openspec validate digitalizar-y-consultar-mediciones-laboratorio --strict` volvió a pasar. Se comprobaron 23 copias coincidentes de los archivos nuevos en SDD y `git diff --check` pasó en los tres repositorios.

### Datos ficticios en la copia verificada

Paciente `43`, Lucia Laboratorio Demo. Clínica `2`, examen `51` (`CU39-DEMO`) y médico de prueba `16` (usuario).

| Fecha | Resultado y trabajo | Documento | Mediciones |
|---|---:|---:|---|
| 12/10/2026 | `2` (`CONFIRMADO`, intento 2) | `49` | Cuatro, todas vigentes en versión 1. Glucosa `aa896298-8f3d-4e69-9f72-1f73aeab7fdf`. |
| 16/11/2026 | `3` (`CONFIRMADO`, intento 1) | `50` | Cuatro, todas vigentes en versión 1. Glucosa `2320a886-e035-46ba-978e-e6820e7c3548`. |

## Trazabilidad para la defensa

Las rutas backend siguientes son relativas a `backend_Telemedicina/app/modules/medical_records/`. Las rutas Angular son relativas a `frontend_Telemedicina/src/app/features/medical-records/`.

| CU | Archivo | Responsabilidad y llamadas para los diagramas |
|---|---|---|
| CU39 | `laboratory_measurements/router.py`, `dependencies.py` | `start_extraction` llama a `service.start` y programa `process`. `clinician` valida rol, clínica, perfil activo, lectura y descarga. `reviewer` añade revisión. |
| CU39 | `laboratory_measurements/service.py`, `extraction.py`, `catalog.py` | `process` reutiliza el archivo CU11 y llama a `validate_file`, `extract` y `match_patient`. `extract` usa `app/core/conversational_ai.py::gemini_client`. `save`, `verify_identity`, `confirm` y `rectify` validan revisión, titularidad y transacción. `identify_parameter` y `normalize_unit` aplican el catálogo. |
| CU39 | `laboratory_measurements/models.py`, `schemas.py` | `ExtractionJob` identifica el trabajo por `id_resultado`. `MeasurementVersion` usa `medicion_id` y `version`. `Extraction`, `Measurement`, `Job` y `Version` representan la salida validada del proveedor y la API. `ResultadoLaboratorio` y su archivo siguen siendo los de CU11. |
| CU39 Angular | `documentos/resultados-laboratorio/components/laboratory-measurements/laboratory-measurements.ts`, `measurement-editor.ts` (mismo directorio) | El detalle CU11 monta `LaboratoryMeasurements`. `fetch`, `start`, `save`, `verify`, `confirm` y `rectify` llaman a `LaboratoryMeasurementsService`, ubicado en `documentos/resultados-laboratorio/services/laboratory-measurements.service.ts`. `measurement-editor.ts` representa la edición de filas. |
| CU40 | `laboratory_evolution/router.py`, `service.py`, `schemas.py` | `laboratory_evolution` reutiliza `clinician` y llama a `read`. `read` filtra `MeasurementVersion` de CU39 y `ResultadoLaboratorio` de CU11 por clínica, paciente, fecha y estado. `group_series` devuelve `Series` y `Point` y calcula diferencias decimales. |
| CU40 Angular | `hce/laboratory-evolution/laboratory-evolution.ts` | `LaboratoryEvolution` llama a `LaboratoryMeasurementsService.evolution`, cancela peticiones obsoletas y renderiza con Chart.js. `select` resuelve el punto a su medición. El enlace dirige al detalle CU11, donde `laboratory_results/service.py::descargar` autoriza la apertura del archivo. |

## Guion de defensa

1. En `backend_Telemedicina`, con el entorno local configurado para la copia verificada, define `$env:PYTHONPATH = '.'` y ejecuta `.\.venv\Scripts\python.exe scripts/run_neon_first_round.py <host-Neon-verificado>` si el puerto `8000` está libre. El lanzador verifica los motores contra el host configurado, escucha en loopback, apaga las tareas de inicio y fuerza almacenamiento local para esta demostración. En `frontend_Telemedicina` ejecuta `npm.cmd start -- --host 127.0.0.1 --port 4217` si el puerto está libre. Ambos procesos se iniciaron al retomar.
2. Entra con el médico ficticio de la clínica 2 y abre **Resultados de Laboratorio → Perfil ficticio de prueba CU39** del 16 de noviembre, o navega a `http://127.0.0.1:4217/admin/resultados-laboratorio/3`. Abre el PDF con **Ver archivo**. Muestra las cuatro filas vigentes y la versión 1. Los resultados 2 y 3 ya están confirmados.
3. Para demostrar extracción en vivo, usa un informe ficticio nuevo de la misma paciente en un resultado CU11 nuevo, con fecha distinta. Puedes generarlo a partir de `backend_Telemedicina/scripts/cu39_cu40_demo_reports.py`. Pulsa **Extraer mediciones**, vuelve a abrir la pantalla y coteja borrador y PDF. Comprueba que la fecha todavía se excluye de evolución, marca las filas revisadas, guarda el borrador y pulsa **Confirmar mediciones**.
4. Abre **Ver evolución de laboratorio** o `http://127.0.0.1:4217/admin/pacientes/43/evolucion-laboratorio`. Filtra glucosa entre el 12 de octubre y el 16 de noviembre para aislar los dos puntos de referencia. Compara gráfica y tabla, pulsa el punto de 93 mg/dL y sigue **Abrir informe fuente → Ver archivo**. Muestra el operador y el cualitativo en sus tablas o en el informe, y explica la conservación de versiones con la prueba aislada.

## Límites y estado de cierre

- Flujo principal validado de extremo a extremo con PDF en Chrome. JPG y PNG se verificaron con el adaptador y Gemini real. Las pruebas de rectificación, anulación y concurrencia usaron un proveedor simulado en PostgreSQL local.
- Las series comparan números exactos con el mismo parámetro, unidad, muestra y método. Las unidades reconocidas distintas tienen series separadas. Las unidades desconocidas, intervalos, cualitativos y valores con operador conservan sus datos en la tabla. La normalización conserva cantidades y resuelve variantes de escritura de la unidad. El sistema no hace interpretación clínica. La escritura manuscrita, la conexión a laboratorios externos y el acceso del paciente a CU40 quedan fuera de este alcance.
- Los PDF ficticios de la demostración siguen disponibles en el almacenamiento local. Al cierre, FastAPI y Angular atendían en `127.0.0.1:8000` y `127.0.0.1:4217`, con las entregas externas y trabajos automáticos desactivados en la API. El PostgreSQL aislado de pruebas se detuvo. Queda la advertencia de presupuesto Angular ya registrada, sin bloqueo para la defensa.


## Comprobación en Render con R2

El médico ficticio de clínica 2 consultó por HTTP la evolución del paciente 43 en el backend publicado. Los resultados 2 y 3 tenían un trabajo confirmado y cuatro mediciones vigentes cada uno. La serie de glucosa devolvió 87 mg/dL el 12/10/2026 y 93 mg/dL el 16/11/2026, con diferencia de 6 mg/dL. Las dos descargas de CU11 respondieron HTTP 200. Cada PDF coincidió con el SHA-256 del manifiesto y se leyó su fecha y valor impresos. Neon confirmó una entrada real de auditoría por resultado para el médico ficticio. La prueba web anterior de gráfica, tabla y visor corresponde al entorno local. Queda pendiente repetir visualmente ese recorrido en Vercel. No se ejecutaron nuevas extracciones, confirmaciones ni migraciones.

## Continuación después de integrar el PR #1

Render y Vercel activaron el commit `79d5d42a681e16144bd0607929827da4c838f925`. La ronda anterior ya comprobó los dos archivos de R2, sus hashes, su contenido y la auditoría normal mediante la API publicada. Tras el despliegue se comprobó en Chrome la navegación al listado desde la nueva ayuda. Después del corte la inspección de la ventana disponible fue rechazada por contener otra conversación y el conector no pudo abrir una pestaña dedicada. Para finalizar la prueba visual, abrir desde Chrome la evolución del paciente 43 como médico de clínica 2, verificar los dos puntos y la tabla y seguir Abrir informe fuente → Ver archivo para 49 y 50. No se repiten extracciones ni confirmaciones de mediciones.


Al retomar también se verificó la API publicada después del nuevo despliegue. Una vez disponible Render, la evolución devolvió 87 y 93 mg/dL con diferencia de 6 mg/dL. Ambos PDF devolvieron HTTP 200 y coincidieron con los hashes del manifiesto, las fechas y los valores impresos. Neon registró una entrada nueva de auditoría normal por cada resultado, sin interceptores. Esta comprobación fue HTTP. La inspección visual de gráfica, tabla y visor continúa pendiente.

## Pulido de la presentación de evolución

El usuario verificó manualmente en la web publicada la gráfica y la tabla del paciente ficticio 43 de clínica 2. Vio 87 y 93 mg/dL, diferencia de 6 mg/dL, y abrió los PDF originales del 12/10/2026 y 16/11/2026. Esta evidencia precede al pulido visual.

El cambio local de CU40 solo toca la plantilla Angular. Integra el encabezado y el retorno a historia clínica, distribuye filtros según el ancho y mantiene una gráfica adaptable, una tabla con desplazamiento horizontal y el acceso al informe fuente. No modifica fórmulas, mediciones, unidades, referencias, operadores ni permisos. CU39 conserva la extracción, confirmación y trazabilidad existentes. En el siguiente despliegue, repite solo la inspección visual en escritorio y móvil y comprueba los dos enlaces fuente con el paciente ficticio. No abras nuevas extracciones ni confirmaciones.
