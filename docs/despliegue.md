# Preparación de Render, Vercel y Neon

## Render

Seleccionar `main`, el servicio Python y `backend_Telemedicina` como Root Directory. El [blueprint raíz](../render.yaml) define solo la API con despliegue automático desactivado. El archivo histórico de CU17 está en [referencias de CI anteriores](ci-anterior/render-cu17.yaml). Ese archivo histórico incluye un cron y requiere una decisión posterior antes de usarlo.

| Ajuste | Valor |
|---|---|
| Python | 3.12 según `.python-version` |
| Instalación | `python -m pip install -r requirements.txt` |
| Inicio inicial | `python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT --lifespan off` |
| Health check | `/` |
| CORS | `CORS_ALLOW_ANY_ORIGIN=false` y `CORS_ORIGINS=https://<proyecto>.vercel.app`. Para varios entornos aprobados, separar orígenes con comas e incluir esquema y puerto cuando aplique. |

El inicio con `--lifespan off` conserva el perfil de validación local y evita los planificadores de arranque, incluidas las copias de seguridad. También omite la comprobación de criptografía de recetas que ejecuta el lifespan normal. Mantener además `OUTBOX_ENTREGA_ACTIVA=false`, `OUTBOX_WORKER_ACTIVO=false`, `SUBSCRIPTION_CYCLE_WORKER_ENABLED=false`, `BILLING_CU36_WORKER_ENABLED=false`, `EMAIL_ENABLED=false` y `SMS_PROVIDER=console`. Dejar sin configurar proveedores de correo, push y cobro durante el arranque inicial. No habilitar el cron CU17 ni ejecutar sus scripts manualmente. Antes de activar entregas, revisar primero los eventos pendientes en la base objetivo. [Directorios raíz en Render](https://render.com/docs/monorepo-support) · [Variables y secretos](https://render.com/docs/configure-environment-variables)

Configurar los siguientes valores en el gestor de variables de Render:

- `DATABASE_URL` de la base autorizada con TLS, o el grupo `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_SSLMODE=require` y, si la conexión lo pide, `DB_CHANNEL_BINDING=require`. El blueprint propone la primera opción.
- `JWT_SECRET_KEY`, `JWT_REFRESH_SECRET_KEY` y `JWT_RESET_SECRET_KEY` con valores distintos, aleatorios y estables. Mantenerlos entre reinicios. La generación temporal de valores de desarrollo no es adecuada para más de un proceso ni para sesiones que deban sobrevivir a reinicios.
- `GEMINI_API_KEY`, `AI_HELP_MODEL`, `AI_BOOKING_MODEL`, `AI_BOOKING_TIMEZONE` y `AI_LAB_EXTRACTION_MODEL`. Se probaron los tres modelos configurados como `gemini-3.5-flash-lite`. La zona inicial es `America/La_Paz`. El proveedor de CU18 usa su propia configuración.
- `STORAGE_BACKEND` y las variables del almacenamiento que se elija. Ver la sección de documentos antes de autorizar cargas.

## Vercel

Seleccionar `frontend_Telemedicina` como Root Directory y Node.js 22.12 o posterior compatible con Angular 21. [vercel.json](../frontend_Telemedicina/vercel.json) usa `npm ci` respetando `.npmrc`, `npm run build:vercel` y `dist/frontend_Telemedicina/browser`. El build requiere `API_BASE_URL=https://<api>.onrender.com`. La variable es pública, contiene solo el origen HTTPS y habilita las peticiones directas a Render. El rewrite a `/index.html` permite abrir y recargar rutas como `/admin/pacientes/43/evolucion-laboratorio`. El proyecto es estático y Vercel sirve su salida sin un proceso de inicio. Configurar el origen real de Vercel en Render antes de probar el navegador. [Monorepos en Vercel](https://vercel.com/docs/monorepos) · [Configuración de build](https://vercel.com/docs/builds/configure-a-build)

## Neon y migraciones

1. Comprueba el host, la rama y la base en el panel de Neon. Verifica que la cadena use TLS, y usa preferentemente una conexión directa para Alembic. Mantén la URL fuera del historial de comandos y del repositorio.
2. Consulta `SELECT version_num FROM alembic_version` en el destino. Desde el backend compara con `python -m alembic heads` y `python -m alembic current`.
3. La revisión `cu39_lab_mediciones_034` ya está aplicada en la copia de la demostración. Si la base de un futuro despliegue es distinta, revisa sus diferencias y el respaldo antes de autorizar cualquier migración. Solo entonces aplica la revisión prevista mediante Alembic. No incluyas `upgrade` ni `create_all` en el arranque de Render.
4. Después verifica conectividad, revisión y tablas esperadas. Conserva las evidencias de la base de demostración.

## PDF e imágenes

En el perfil local, CU11 y CU12 escriben bytes bajo `STORAGE_LOCAL_DIR`, cuyo valor habitual es `storage_documents`. Neon guarda las referencias y metadatos del documento. CU39 lee el mismo archivo autorizado y persiste el trabajo, las mediciones y sus versiones en PostgreSQL. CU40 vuelve al resultado CU11 para abrir el original. Las copias de PostgreSQL no incluyen esos bytes.

El backend ya dispone de almacenamiento privado compatible con S3. Para un futuro despliegue, configura `STORAGE_BACKEND=r2` o `minio` con `MINIO_ENDPOINT`, `MINIO_BUCKET`, `MINIO_ACCESS_KEY`, `MINIO_SECRET_KEY` y `MINIO_SECURE=true`. Mantén el bucket privado. Antes del cambio importa por separado los archivos aprobados conservando exactamente sus claves de objeto y sus hashes. Abre como médico autorizado los PDF e imágenes de prueba tras una recarga y un reinicio, y comprueba el rechazo sin permisos. Como alternativa, un disco persistente de Render permite `STORAGE_BACKEND=local` y `STORAGE_LOCAL_DIR=/var/data/documentos` si se monta bajo `/var/data`. [Discos persistentes de Render](https://render.com/docs/disks)

Los adjuntos de alta de clínica se manejan por separado en `uploads/tenant_documents`. Si esa funcionalidad se habilita, requiere respaldar y montar esa ruta por separado o adaptar su persistencia en otra tarea. Los informes ficticios que respaldan las evidencias quedan en la ubicación local autorizada. La elección del almacenamiento, la importación y sus comprobaciones quedan pendientes para el despliegue.
