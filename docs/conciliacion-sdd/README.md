# Conciliación del monorepo

La carpeta de trabajo original agrupaba cuatro repositorios hermanos. Los tres repositorios de aplicación también indexaban `specs` como gitlink, sin archivos locales en esas carpetas. En el monorepo, `openspec/` contiene directamente las especificaciones, contratos y cambios, y `AGENTS.md` aplica desde la raíz. Se conservaron las instrucciones y configuraciones SDD de `.agents`, `.gemini`, `.claude` y `.cursorrules`.

Se usaron las carpetas ejecutables que sirvieron para la validación web como estado de aplicación. Se compararon con cada copia SDD incluyendo archivos sin commit. Las copias SDD no tenían archivos de aplicación exclusivos por ruta. Sus 28 variantes de contenido se conservan como diffs de referencia en este directorio, incluidas las diferencias del guard de clínica, la agenda, la vinculación médica, las notificaciones y la configuración. Aplicarlas cambiaría el comportamiento validado. Las decisiones y evidencias de CU37–CU40 se conservan en los registros de continuidad.

Las configuraciones anteriores de CI y Render se guardaron como referencia bajo `docs/ci-anterior/`, fuera de GitHub Actions. Las configuraciones vigentes para el futuro despliegue son `render.yaml` en la raíz y `frontend_Telemedicina/vercel.json`.

Se excluyeron de la publicación configuraciones locales y Firebase, archivos de base de datos, guiones antiguos con cuentas o conexiones configuradas, adjuntos clínicos, compilaciones y dependencias instaladas. Las guías históricas se conservaron con sus credenciales retiradas. Las copias y los historiales originales permanecen disponibles en su ubicación inicial.
