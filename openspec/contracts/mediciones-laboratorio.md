# API CU39 — Digitalización y validación

Base `/api/v1/resultados-laboratorio/{id_resultado}/mediciones`. Solo médico de la clínica autenticada. Se aplican lectura y descarga CU11 y, salvo lectura del estado, permiso de revisión CU11. El resultado debe estar incorporado para mutar.

| Método y subruta | Entrada | Respuesta |
|---|---|---|
| GET base | Ninguna | Trabajo actual o null, borrador y mediciones por versión |
| POST `/extraer` | `reintentar` booleano opcional | Trabajo persistido. 202 mientras procesa |
| PUT `/borrador` | `revision`, `filas` | Borrador guardado |
| POST `/identidad` | `revision`, `motivo` | Correspondencia comprobada manualmente |
| POST `/confirmar` | `revision`, `operacion` UUID | Confirma filas revisadas y devuelve versiones |
| POST `/{medicion_id}/rectificar` | `version` esperada, `operacion` UUID, `motivo`, `fila` | Versión rectificada y versiones anteriores |

El trabajo devuelve `estado` PROCESANDO, BORRADOR, FALLIDO o CONFIRMADO, `revision`, `intentos`, `identidad` COINCIDE, DISCREPA, INDETERMINADA o VERIFICADA, `error`, `filas` y `mediciones`. Cada fila lleva `id` UUID, `nombre_original`, `parametro`, `tipo` NUMERICO, CUALITATIVO o INTERVALO, `valor_original`, `valor_numerico`, `operador`, `intervalo_min`, `intervalo_max`, `unidad_original`, `referencia_original`, `referencia_min`, `referencia_max`, `fecha_examen`, `muestra`, `metodo`, `pagina`, `fragmento` y `revisada`. `unidad_normalizada` se calcula en servidor. Los campos no informados permanecen nulos. El número y los límites usan decimales.

Se admite un máximo de 100 filas. Una revisión obsoleta, identidad sin verificar, operación no compatible o fuente anulada produce 409. Toda fila retenida debe revisarse antes de confirmar. Quitarla del borrador la descarta. La rectificación conserva el ID lógico, crea otra versión, conserva las anteriores y exige motivo. El resultado, paciente, archivo, autores y fechas se determinan en el servidor.

PDF/JPG/PNG de hasta 8 MiB, cinco páginas y 20 megapíxeles por imagen. Archivo temporal solo en memoria durante la petición Gemini. Fallos de formato, ilegibilidad, protección o proveedor quedan registrados como códigos sin datos del informe. Límite de 25 segundos, sin reintentos automáticos, tres intentos explícitos como máximo y recuperación después de 90 segundos. `AI_LAB_EXTRACTION_MODEL` inicia en `gemini-3.5-flash-lite`.
