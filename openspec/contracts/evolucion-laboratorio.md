# API CU40 — Evolución

`GET /api/v1/pacientes/{id_paciente}/evolucion-laboratorio` admite `parametro`, `desde` y `hasta`. Solo médico de la clínica autenticada con lectura de resultados y permiso de archivo. Devuelve `parametros` del catálogo, `mediciones` autorizadas, `series` y `avisos`. Cada medición refiere `id_resultado` e incluye los campos originales de CU39. Cuando la fecha del informe falta se usa la fecha validada del resultado CU11 para ordenar y graficar, indicándola como fecha de origen CU11.

Solo versiones vigentes y confirmadas de resultados incorporados. La gráfica muestra valores exactos con unidad verificada. Cada serie compara el mismo parámetro, unidad, muestra y método. Los puntos con contexto incompleto se muestran sin enlace comparativo. Los valores con operador, intervalos y cualitativos se muestran en la tabla. Las referencias se muestran por fila. Se conservan puntos distintos del mismo día.

`series` incluye el ID de cada punto, su fecha, valor exacto y unidad, y una diferencia entre los dos últimos puntos comparables de una serie cuando existen. Las consultas están acotadas a 500 mediciones por respuesta y avisan si se requiere acotar el período. El informe se abre mediante el detalle y endpoint de descarga CU11.

La vista web se mantiene dentro del panel clínico con retorno a la historia clínica, filtros adaptables, gráfica, tabla con desplazamiento horizontal y acción de abrir el informe fuente. La presentación no modifica cálculos ni alcance de acceso.
