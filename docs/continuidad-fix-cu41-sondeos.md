# CU41 · Estabilización del acceso web · 10/12/2026

Rama fix/cu41-sondeos-acceso-paciente, basada en el main remoto 1d0a48e62d54964cea7923f8f61bc3b4c346a0e8. La copia original de telemedicina-repe conserva su rama y sus cambios. La investigación de las 00:24 sigue abierta. Las capturas no proporcionaron ID de la petición, estado HTTP ni cuerpo.

## Evidencia

- Con latencia en Angular original, se reprodujeron cuatro GET de presencia y tres GET de señalización simultáneos, además de una petición de la cita anterior que quedaba activa al cambiar de cita.
- Con PostgreSQL aislado y la dependencia get_db real, la consulta HTTP autenticada del paciente devolvió DISPONIBLE mientras la respuesta de presencia de la médica estaba deliberadamente detenida. También respondieron health, chat y señalización. Una cuenta ajena recibió 404. Al finalizar las peticiones, el pool registró cero conexiones prestadas y PostgreSQL cero sesiones idle in transaction para la base de prueba. Las cinco comprobaciones focalizadas de integración local, acceso y CU41 pasaron. El primer ensayo conjunto compartió las tablas de presencia en memoria entre bases de prueba con los mismos ID; se aisló ese estado en el ensayo y se repitió la comprobación.
- Las rutas sondeadas y sus dependencias de base son síncronas. get_db cierra en finally. No se reprodujo una fuga o bloqueo que requiera modificar el backend.

- Angular: 19 pruebas focalizadas de acceso, sondeos, micrófono y autenticación aprobadas. El build de producción pasó con los avisos de presupuesto existentes. OpenSpec validó el cambio en modo estricto y las 13 especificaciones base.

## Ajuste

- teleconsulta-sondeo.ts programa un solo ciclo por canal, timeout de 5 s y retroceso de hasta 8 s. ChatConsultaRealtimeService y WebrtcTeleconsultaService cancelan sondeos al salir o cambiar de cita. Una autorización de cámara demorada no vuelve a crear una sala abandonada.
- TeleconsultaPacienteComponent acota a 10 s cada comprobación y entrada. Distingue sesión expirada, acceso denegado, cita no encontrada y fallos temporales. Tras un fallo temporal, el botón de reintento hace un GET. Solo el botón de entrada revalida y realiza el POST de presencia.
- Alcance de publicación: Vercel. Código, configuración y base de Render permanecen como estaban. Ninguna cita de defensa se utilizó o modificó.

## Siguiente paso

Después de una revisión satisfactoria, integrar manualmente el PR de la rama y esperar la publicación de Vercel sobre main. Comprobar el SHA en el panel. Con una cita ficticia vigente acordada para la prueba, abrir primero como médica y después entrar como paciente desde otra sesión. Comprobar GET de acceso, presencia y salida/reentrada. Si ambas partes entran, verificar audio/vídeo, consentimiento bilateral, ambas voces y confirmación médica del resumen. No usar 239, 240 ni 248 para el diagnóstico.
