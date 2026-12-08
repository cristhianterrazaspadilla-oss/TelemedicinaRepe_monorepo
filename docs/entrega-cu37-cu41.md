# Entrega CU37–CU41

Alcance definitivo. CU41 registra y consulta transcripción y resumen de videoconsulta. La entrega amplía el asistente, la reserva y el flujo de informe y evolución. El mapa corporal y las propuestas anteriores quedan fuera.

## Mapa de defensa

Las rutas son relativas a la raíz. Los controles de rol, clínica y titularidad se aplican en la API. Los destinos de cada cliente complementan esos controles.

| Función | Angular | Flutter y salida web | Referencia de backend |
|---|---|---|---|
| CU37 · ayuda, dictado y navegación | `frontend_Telemedicina/src/app/features/communications/assistant-panel/assistant-panel.ts` envía texto, conserva contexto y resuelve acciones. | `mobile_telemedicina/lib/features/communications/presentation/controllers/conversational_assistant_controller.dart`: `bind`, `init`, `send`, `_help`. `presentation/screens/conversational_assistant_screen.dart`: `_dictate`, `_action`. `presentation/controllers/assistant_web_destinations.dart` registra los destinos que se abren en Angular. | `backend_Telemedicina/app/modules/communications/contextual_help/router.py`, `service.py`, `queries.py` y `video.py`. La ayuda y las consultas respetan el rol autenticado. Groq entrega dictado editable y Gemini interpreta el turno. |
| CU38 · reserva | El mismo panel y `booking-options.ts` presentan preferencias, propuesta y botón de confirmación. | `conversational_assistant_controller.dart`: `startBooking`, `search`, `propose`, `confirm`. `mobile_telemedicina/lib/features/communications/data/services/conversational_assistant_service.dart` conecta con los mismos endpoints. La confirmación requiere el botón. | `backend_Telemedicina/app/modules/appointments/conversational_booking/service.py` recupera propuestas por sesión, consulta agenda y revalida al confirmar. |
| CU39 · cámara, informe y mediciones | `frontend_Telemedicina/src/app/features/medical-records/documentos/resultados-laboratorio/components/laboratory-camera/laboratory-camera.ts` integra la captura con el formulario existente. | `mobile_telemedicina/lib/features/medical_records/presentation/screens/lab_report_upload_screen.dart`: `_select`, `_attach`, `_submit`. `lab_measurements_screen.dart`: `_run`, `_edit`, `_confirm`, `_rectify`. `data/services/lab_measurements_service.dart`: `upload`, `extract`, `save`, `identify`, `confirm`. Interfaz nativa para el médico autorizado. | `backend_Telemedicina/app/modules/medical_records/laboratory_results/router.py` guarda el original. `laboratory_measurements/router.py` y `service.py` separan extracción con Gemini, revisión, confirmación y versiones. |
| CU40 · evolución y original | `frontend_Telemedicina/src/app/features/medical-records/hce/laboratory-evolution/laboratory-evolution.ts` muestra series y fuentes. | `mobile_telemedicina/lib/features/medical_records/presentation/screens/lab_evolution_screen.dart`: filtro por parámetro, gráfica, tabla y `_source`. `lab_result_viewer_screen.dart` abre el informe autorizado. | `backend_Telemedicina/app/modules/medical_records/laboratory_evolution/router.py` y `service.py` filtran mediciones confirmadas y vigentes y agrupan series compatibles. |
| Videoconsulta y acceso desde el asistente | Salas `frontend_Telemedicina/src/app/features/admin/consulta-virtual` y `features/teleconsulta-paciente`. | `conversational_assistant_screen.dart::_video` consulta acceso por cita. El paciente entra de forma nativa en `mobile_telemedicina/lib/features/teleconsulta/presentation/screens/videollamada_movil_screen.dart`, que invoca `WebrtcMovilService.iniciarSesion`. La médica abre `/admin/teleconsulta/{id}` en Angular y usa su sesión del navegador. El enlace contiene ruta e ID. | `backend_Telemedicina/app/modules/communications/router.py` y `teleconsulta_access.py` validan participantes, modalidad, clínica y horario. |
| CU41 · consentimiento, captura y publicación | `frontend_Telemedicina/src/app/features/communications/teleconsulta-transcription/transcription-panel.ts` captura la pista física local seleccionada en `core/services/webrtc-teleconsulta.service.ts::pistaMicrofonoDe`. La médica revisa y publica en la sala web. | `mobile_telemedicina/lib/features/teleconsulta/presentation/screens/teleconsulta_transcription_panel.dart`: `_run` envía consentimiento y retirada, `_allowed` comprueba la autorización y `_record` y `_stop` gestionan captura; el WebRTC sigue separado. `data/services/android_call_audio_capture.dart::start` usa INPUT del micrófono Android. `TeleconsultaRecordsScreen`, accesible desde `mobile_telemedicina/lib/features/appointments/presentation/screens/mis_citas_screen.dart`, consulta el histórico. iOS puede continuar sin transcribir o abrir Angular. | `backend_Telemedicina/app/modules/communications/transcription/service.py`: `consentimiento`, `admitir_segmento`, `resolver_segmento`, `estado`, `borrador` y `confirmar`. Cada participante aporta su micrófono, el backend atribuye los fragmentos, deduplica y descarta los pendientes invalidados. El paciente recibe el resumen solo después de la confirmación médica. |

Parte de la presentación Flutter consume mapas JSON. Para explicar validación y transiciones, usar los contratos y esquemas de backend. El acceso híbrido de la médica y la salida web de destinos administrativos son parte del diseño. La aplicación no implementa una sala médica nativa ni captura CU41 nativa en iOS.

## Orden del merge y la publicación manual

1. Antes de integrar, en Render confirma que Auto-Deploy esté **Off**. En Vercel, si quieres solo publicación manual, ve a **Settings → Build and Deployment → Ignored Build Step** y elige **Don't build anything** o una orden personalizada `exit 0`. La rama de esta entrega ya excluye previews automáticas en `vercel.json`. [Render](https://render.com/docs/deploys) · [Vercel](https://vercel.com/docs/project-configuration/project-settings)
2. Revisa y haz merge manual del PR #5 hacia `main`, conservando su rama hasta retargetear el PR dependiente. Si usas **Create a merge commit**, se mantiene su commit como ancestro y puedes cambiar la base del PR CU37–CU41 a `main` directamente. En **Files changed**, comprueba que solo aparezca la entrega nueva. Si el #5 se integró con squash, crea una rama desde `main` actualizado y cherry-pick de los commits exclusivos de la entrega. Revisa el diff antes de integrar. Integra manualmente el PR de CU37–CU41 y anota el SHA efectivo de `main`.
3. Prepara Neon antes de desplegar la aplicación. En el destino autorizado, revisa rama, base, respaldo y revisión. Usa una conexión **directa con TLS**, suministrada al proceso mediante secretos. Desde `backend_Telemedicina` del SHA integrado, ejecuta los dos primeros comandos. El tercero se ejecuta solo si el destino está en `cu39_lab_mediciones_034` y la tabla aún no existe. Si ya está en `cu41_transcripcion_035`, verifica la tabla y omite el upgrade. Ante otra revisión, identifica las migraciones faltantes y su impacto antes de proceder. [Conexiones Neon](https://neon.com/docs/connect/connection-pooling)

   ```sh
   python -m alembic heads
   python -m alembic current
   python -m alembic upgrade cu41_transcripcion_035
   python -m alembic current
   ```

   La revisión crea `teleconsulta_transcripciones` y su índice de clínica. El downgrade elimina la tabla, incluidos sus registros. Nunca añadir Alembic al inicio de Render. En PostgreSQL local está confirmada como `head`; la revisión efectiva de Neon se comprueba en el paso manual.

4. **Render.** Usa el servicio `telemedicina-repe-api`, raíz `backend_Telemedicina`, rama `main`, instalación `python -m pip install -r requirements.txt` e inicio `python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1 --lifespan off`. Conserva una sola instancia porque presencia y señales están en memoria. Configura las variables de la tabla y selecciona **Deploys → Manual Deploy → Deploy a specific commit**, con el SHA integrado. Comprueba `/health`, los logs de arranque y los endpoints autenticados. [Despliegue por SHA en Render](https://render.com/docs/deploys#deploying-a-specific-commit)
5. **Vercel.** Raíz `frontend_Telemedicina`, `npm ci`, `npm run build:vercel`, salida `dist/frontend_Telemedicina/browser` y `API_BASE_URL` con el origen HTTPS de Render. En **Deployments → Create Deployment**, indica el SHA publicado en Render. Si el ajuste de ignorar builds cancela esta operación, en el despliegue usa **Redeploy**, desmarca **Use project's Ignore Build Step** y conserva el mismo commit. Alternativamente, desde un checkout limpio del SHA y el proyecto Vercel enlazado, usa `vercel pull --environment=production`, `vercel build --prod` y `vercel deploy --prebuilt --prod`. Después verifica el origen público y la recarga de una ruta profunda. [Despliegue Git](https://vercel.com/docs/git#creating-a-deployment-from-a-git-reference) · [Despliegue precompilado](https://vercel.com/docs/cli/deploying-from-cli)
6. Comprueba en ambos servicios la misma revisión integrada. Revisa CORS con el origen autorizado, acceso sin sesión a ICE rechazado y respuesta STUN o TURN autenticada. Verifica permisos sobre la cita y el original de laboratorio antes de las pruebas manuales.

## Configuración por entorno

| Área | Nombres o ajustes |
|---|---|
| Render · base y sesión | `DATABASE_URL` con TLS, `JWT_SECRET_KEY`, `JWT_REFRESH_SECRET_KEY`, `JWT_RESET_SECRET_KEY`. Conserva valores existentes entre reinicios. |
| Render · IA | `GEMINI_API_KEY`, `AI_HELP_MODEL`, `AI_BOOKING_MODEL`, `AI_LAB_EXTRACTION_MODEL`, `AI_TELECONSULTA_SUMMARY_MODEL`. La configuración conocida usa `gemini-3.5-flash-lite`. `GROQ_API_KEY`, `GROQ_TRANSCRIPTION_MODEL=whisper-large-v3`, `GROQ_TRANSCRIPTION_TIMEOUT_SECONDS`. `AI_BOOKING_TIMEZONE=America/La_Paz`. |
| Render · CU41 | `TELECONSULTA_TRANSCRIPTION_ENABLED` vale `false` en el blueprint. Habilítala manualmente en el entorno autorizado después del esquema y las claves, para la prueba con participantes ficticios. La captura y el resumen externos usan los datos consentidos de la videollamada. |
| Render · almacenamiento | `STORAGE_BACKEND=r2`, `MINIO_ENDPOINT`, `MINIO_BUCKET`, `MINIO_ACCESS_KEY`, `MINIO_SECRET_KEY`, `MINIO_SECURE=true`. Preserva bucket privado y claves de objeto. Los originales son objetos en R2. Neon guarda sus referencias y mediciones, además de la transcripción textual, estado y resumen CU41. El audio de CU41 es transitorio. No depender del disco efímero de Render. |
| Render · WebRTC y CORS | `CORS_ALLOW_ANY_ORIGIN=false`, `CORS_ORIGINS` igual al origen HTTPS real de Vercel. `WEBRTC_STUN_SERVER` conserva la configuración prevista. Solo configura `WEBRTC_TURN_SERVER`, `WEBRTC_TURN_USERNAME` y `WEBRTC_TURN_CREDENTIAL` juntos con un relay autorizado. ICE exige Bearer y la respuesta es privada sin caché. |
| Render · ejecución | Una instancia, un worker, `--lifespan off`. Conservar `OUTBOX_ENTREGA_ACTIVA=false`, `OUTBOX_WORKER_ACTIVO=false`, `SUBSCRIPTION_CYCLE_WORKER_ENABLED=false`, `BILLING_CU36_WORKER_ENABLED=false`, `EMAIL_ENABLED=false`, `SMS_PROVIDER=console`. |
| Vercel y APK | Vercel solo necesita `API_BASE_URL`, origen HTTPS público. Define `API_BASE_URL` y `TELEMEDICINA_WEB_URL` en Flutter al compilar. El segundo valor es el origen HTTPS Angular sin ruta ni credenciales. |

Los clientes envían presencia y SDP/ICE por los endpoints HTTP autenticados que ya usa CU15. Los medios fluyen por WebRTC. Dos equipos en una misma red pueden comunicarse mediante candidatos locales o STUN. En redes distintas o con NAT restrictivo, STUN puede resultar insuficiente; verificar un TURN válido y la conexión real antes de acreditar ese escenario. No se necesita un WebSocket nuevo para CU41.

## APK y pruebas que faltan

`flutter doctor -v` detectó Flutter 3.50.2 y ausencia de Android SDK. Una APK de prueba requiere JDK 17 según Gradle, SDK Android con plataforma, Build Tools y NDK que pide Flutter, licencias y un dispositivo o emulador. El archivo Firebase de cliente existente permanece sin cambios. No se necesitan claves de Render, Gemini, Groq o Neon en Flutter. La firma debug sirve solo para pruebas. [Compilar Android con Flutter](https://docs.flutter.dev/deployment/android)

```powershell
flutter doctor -v
flutter doctor --android-licenses
flutter pub get
flutter build apk --debug --dart-define=API_BASE_URL=https://telemedicina-repe-api.onrender.com --dart-define=TELEMEDICINA_WEB_URL=https://telemedicina-repe-monorepo.vercel.app
adb install -r build/app/outputs/flutter-apk/app-debug.apk
```

- **Evidencia manual comunicada.** Confirmados el asistente web y Lista de espera, y la apertura y captura de la cámara Angular con opciones visibles de repetir, adjuntar y cancelar.
- **CU39–CU40.** Como médica autorizada en el entorno objetivo, fotografía un informe legible de un paciente ficticio. Adjunta, guarda, extrae, revisa y confirma. Abre evolución y el original desde otra sesión autorizada. Comprueba archivo y valores después de recargar.
- **CU41.** Usa una cita virtual ficticia vigente y dos participantes. Primero prueba la llamada sin aceptar la transcripción. Luego ambos aceptan, alternan intervenciones con auriculares y uno retira consentimiento. La llamada debe continuar. Finaliza, revisa el texto parcial de ambos, genera y corrige el borrador, y confirma. El paciente puede consultar el resumen publicado; debe permanecer oculto mientras sea borrador. Repite primero en la misma red y después entre redes distintas si el ICE disponible lo permite.
- **Android.** Instala la APK de prueba, inicia sesión y verifica sugerencias y reserva por rol. Prueba paciente Android con médica Angular, consentimiento, retirada y consulta del resumen. Como médica, prueba cámara CU39 y evolución CU40, además de la apertura de Angular desde el asistente. El build Flutter web y las pruebas de API no sustituyen esta ejecución.

## Verificaciones de publicación

- PostgreSQL aislado en loopback, base `cu37_consultas` y revisión `cu41_transcripcion_035` instalada. Las pruebas utilizan una base efímera de ese servidor. Neon conserva pendiente la migración CU41.
- Backend: 19 pruebas focalizadas de CU37, acceso a teleconsulta, CU39–CU40 y CU41. Incluyen ICE autenticado, consentimiento, orden y reintentos de segmentos, y permisos de publicación.
- Angular: 62 pruebas en cuatro archivos y compilación de producción con el origen HTTPS de Render. La compilación conservó cuatro avisos de tamaño.
- Flutter: 48 pruebas focalizadas. Análisis sin errores ni advertencias, con 138 diagnósticos informativos. Compilación y ejecución Android pendientes por falta de Android SDK.
- OpenSpec: `doctor`, validación estricta del cambio `completar-cu37-cu41` y 13 especificaciones base aprobadas, con avisos en especificaciones base. Esta ronda usó proveedores simulados en las pruebas automatizadas.

Para reproducir las cuentas, informes y ventanas ficticias, consulta [Datos de defensa CU37–CU41](datos-defensa-cu37-cu41.md).
