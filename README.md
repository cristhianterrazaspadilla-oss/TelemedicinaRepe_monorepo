# Telemedicina

Monorepo del backend FastAPI, la web Angular y la aplicación Flutter. Los contratos, especificaciones y cambios propuestos viven en [OpenSpec](openspec/), con instrucciones de trabajo en [AGENTS.md](AGENTS.md).

| Directorio | Contenido |
|---|---|
| `backend_Telemedicina/` | API, lógica por dominios, Alembic y pruebas |
| `frontend_Telemedicina/` | Web Angular y archivo de configuración Vercel |
| `mobile_telemedicina/` | Aplicación Flutter y código de plataformas |
| `openspec/`, `.agents/`, `docs/` | Especificaciones, contratos, instrucciones, evidencias y guías |

### Ejecución local

En el backend, copia `.env.example` a `.env` si aún no tienes la configuración local. Define la conexión a una base de prueba autorizada, las tres claves JWT y las variables Gemini indicadas en la [guía de despliegue](docs/despliegue.md). Desde `backend_Telemedicina` en PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:OUTBOX_ENTREGA_ACTIVA = 'false'
$env:OUTBOX_WORKER_ACTIVO = 'false'
$env:SUBSCRIPTION_CYCLE_WORKER_ENABLED = 'false'
$env:BILLING_CU36_WORKER_ENABLED = 'false'
$env:EMAIL_ENABLED = 'false'
$env:SMS_PROVIDER = 'console'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --lifespan off
```

Para repetir la demostración con la base y archivos locales ya verificados, el [registro CU39–CU40](docs/continuidad-cu39-cu40.md) incluye el lanzador que valida el host de Neon. Las migraciones son un paso manual y separado.

Desde `frontend_Telemedicina`, usa Node.js 22.12 o posterior compatible con Angular 21:

```powershell
npm.cmd ci
npm.cmd start -- --host 127.0.0.1 --port 4217
```

Abre `http://127.0.0.1:4217`. En `mobile_telemedicina` ejecuta `flutter pub get` y `flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000` para un emulador Android. Para Android, coloca el archivo Firebase del proyecto en `android/app/google-services.json`, que permanece ignorado. En un teléfono físico usa la dirección de red de la máquina y permite explícitamente que la API escuche en esa interfaz.

La rama principal es `main`. Los siguientes cambios se preparan en ramas y se integran mediante merge.

- [Evidencia CU37–CU38](docs/continuidad-cu37-cu38.md)
- [Evidencia CU39–CU40](docs/continuidad-cu39-cu40.md)
- [Preparación de Render, Vercel y almacenamiento](docs/despliegue.md)
- [Decisiones de conciliación de las copias](docs/conciliacion-sdd/README.md)
