# Global Agent Guidelines - Plataforma SaaS Multitenant de Telemedicina

Este archivo define las directrices y estándares técnicos obligatorios para cualquier Agente de Inteligencia Artificial (Antigravity, Gemini, Claude, Cursor, Codex) o desarrollador que opere en este repositorio.

---

## 1. Contexto y Arquitectura del Proyecto

- **Tipo de Plataforma:** Cloud SaaS Multitenant (Software as a Service Multinquilino).
- **Modelo de Inquilinos (Tenants):** Clínicas, consultorios médicos privados y redes de salud operan como Tenants aislados sobre una infraestructura compartida.
- **Estrategia de Datos:** **Pool con Discriminador a nivel de Base de Datos (Shared Database, Shared Schema)** en PostgreSQL (Neon Serverless).
- **Clave de Tenant:** Toda tabla transaccional o clínica incorpora `tenant_id: UUID (NOT NULL, FK a tenants.id)`.
- **Resolución de Inquilino:**
  - Header HTTP `X-Tenant-ID: <UUID>` o claim `tenant_id` en el token JWT.
  - Dependencia FastAPI `get_current_tenant` inyectada en todos los routers.
- **Aislamiento Estricto:** Prohibido el acceso cruzado entre tenants. Acceso a registros ajenos debe responder con `404 Not Found` (o `403 Forbidden`). Unicidad compuesta: `UNIQUE(tenant_id, ci)` y `UNIQUE(tenant_id, correo)`.

---

## 2. Regla de Oro: Spec-Driven Development (SDD)

> [!CAUTION]
> **PROHIBIDO CODIFICAR CÓDIGO DE PRODUCCIÓN SIN CONTRASTAR PRIMERO CONTRA LAS ESPECIFICACIONES (`openspec/specs/`) Y CONTRATOS (`openspec/contracts/`).**
> Ningún endpoint, columna de base de datos, esquema de datos o campo de interfaz puede ser inventado. OpenSpec es la única fuente de verdad.

Todo cambio o nuevo requerimiento sigue el flujo:
1. Propuesta de cambio formal: `openspec new change <nombre-en-kebab-case>`.
2. Especificación formal con verbos RFC 2119 (`The system SHALL ...`) y criterios de aceptación en Gherkin.
3. Actualización de contratos de API en `openspec/contracts/`.
4. Implementación guiada por la especificación.
5. Verificación con `openspec validate --specs` y pruebas automatizadas.

---

## 3. Skills y Estándares Técnicos

Los estándares detallados se encuentran disponibles en las skills de `.agents/skills/` y `.gemini/skills/`:

### 3.1 Backend: FastAPI + SQLAlchemy 2.0 + Alembic + Pydantic v2
- **Estructura Modular por Casos de Uso:** `backend_Telemedicina/app/modules/<dominio>/<caso_de_uso>/` (`router.py`, `service.py`, `schemas.py`, `models.py`, `dependencies.py`).
- **SQLAlchemy 2.0 Asíncrono:** Usar exclusivamente sintaxis `select(...)`, `execute()`, `scalars()` con `AsyncSession`. Prohibido `session.query()`.
- **Filtro de Tenant Obligatorio:** Toda consulta y mutación DEBE incluir `Model.tenant_id == current_tenant.id`.
- **Prevención de Tenant Injection:** Nunca aceptar `tenant_id` en el body de la petición del cliente; se inyecta desde el contexto autenticado del backend.
- **Códigos HTTP Semánticos:** `200 OK`, `201 Created`, `400 Bad Request`, `401 Unauthorized`, `403 Forbidden`, `404 Not Found`, `409 Conflict`, `422 Unprocessable Entity`.
- Ver skill completa: [.agents/skills/fastapi-backend-standards/SKILL.md](.agents/skills/fastapi-backend-standards/SKILL.md).

### 3.2 Frontend Web: Angular Moderno (TypeScript) + Tailwind CSS
- **Standalone Components:** `standalone: true` en todos los componentes. Sin `NgModule`.
- **Reactividad con Signals:** Uso de `signal()`, `computed()` y `effect()` para el estado de la UI.
- **Formularios Reactivos:** Formularios fuertemente tipados con validaciones idénticas a los contratos.
- **Consumo Tipado:** Interfaces TypeScript derivadas directamente de `openspec/contracts/*.md`. Prohibido el tipo `any`.
- **Interceptores Multitenant:** Inyección automática de `Authorization: Bearer <token>` y `X-Tenant-ID: <UUID>`.
- Ver skill completa: [.agents/skills/angular-frontend-standards/SKILL.md](.agents/skills/angular-frontend-standards/SKILL.md).

### 3.3 Frontend Móvil: Flutter (Dart) + Clean Architecture
- **Arquitectura Limpia en Tres Capas:** `Data`, `Domain` y `Presentation` en cada feature dentro de `lib/features/<dominio>/`.
- **Gestión de Estado:** `Provider` / `ChangeNotifier` o `BLoC` con estados atómicos (`Initial`, `Loading`, `Success`, `Error`).
- **Modelos Serializables:** Métodos `fromJson` y `toJson` alineados a los esquemas de Pydantic v2 en `openspec/contracts/`.
- **Seguridad:** Almacenamiento seguro de tokens y `tenant_id` en `FlutterSecureStorage`.
- Ver skill completa: [.agents/skills/flutter-mobile-standards/SKILL.md](.agents/skills/flutter-mobile-standards/SKILL.md).

---

## 4. Verificación Obligatoria
Antes de dar por concluida cualquier interacción que modifique especificaciones o contratos, ejecutar:
```bash
openspec doctor
openspec validate --specs
```
Ambos comandos deben reportar éxito sin errores ni advertencias.

## 5. Compatibilidad acotada autorizada — CU34

Decisión del usuario de 2026-11-03, aplicable exclusivamente al catálogo CU34:
- Módulo funcional: `app/modules/auth/planes/`; esquemas, servicios, permisos y router permanecen allí. Los modelos compartidos Plan/VersionPlan se definen una sola vez en `app/modules/auth/models.py`, como Clinica. En web la pantalla queda en `src/app/features/auth/planes/`, los tipos en `core/models/plan.models.ts` y el cliente HTTP en `core/services/planes.service.ts`, siguiendo clínicas. Ruta `/admin/planes`.
- Usa `Session` síncrona y `get_db` existentes con `select/execute/scalars`; sin nuevas llamadas a `session.query()`.
- Plan y VersionPlan son globales, con identificadores BIGINT compatibles. No tienen tenant ni requieren seleccionar clínica. Todos sus endpoints exigen superadministrador global autenticado.
- El mapeo `Usuario.id_clinica` admite NULL como la migración 001 existente, para conservar la identidad del superadministrador global. Esto no elimina los filtros de clínica de los módulos transaccionales ni cambia las sesiones.
- La auditoría global reutiliza `core.audit.registrar_auditoria` en la misma transacción. `auditoria.id_clinica` puede ser NULL exclusivamente para eventos de `planes` y `versiones_plan`; una restricción mantiene obligatoria la clínica para los demás eventos.
- Solo BOB con dos decimales y ciclo MENSUAL. Esta decisión posterior prevalece sobre las alternativas anual/mensual del documento funcional.
- CU34 no crea suscripciones, no cobra ni renueva. Los consumidores futuros referenciarán una versión concreta.
- Las reglas de aislamiento, permisos y sesiones de los demás módulos permanecen vigentes.

### Excepción acotada — CU11 (sesión síncrona)

Decisión del usuario de 2026-11-18, aplicable exclusivamente a los módulos de resultados y de sincronización de laboratorio de CU11 (`app/modules/medical_records/laboratory_results/` y `app/modules/medical_records/laboratory_sync/`):
- Usan `Session` síncrona con la dependencia `get_db` existente, igual que CU10, CU12 y el resto de módulos actuales del backend. Motivo: hoy no existe infraestructura asíncrona; `get_db`, `get_current_user` y los módulos vecinos son síncronos, y crearla afectaría a toda la aplicación.
- Siguen vigentes `select/execute/scalars`, la prohibición de `session.query()`, el filtro de clínica en toda consulta y mutación, la prohibición de aceptar `tenant_id` o `id_clinica` del cliente, los códigos HTTP semánticos y el resto de las reglas de la sección 3.1.
- Esta excepción NO se extiende a otros módulos ni a código nuevo fuera de CU11.
- La migración a `AsyncSession` se hará de forma transversal en el futuro, para toda la aplicación a la vez.
- Las reglas de aislamiento, permisos y sesiones de los demás módulos permanecen vigentes.

## 6. Compatibilidad acotada de la integración CU31/CU34/CU35

Esta integración conserva `Session/get_db` y la identidad de entidad `id_clinica`
BIGINT ya utilizadas por CU31, con `select/execute/scalars` para consultas nuevas.
Las solicitudes CU35 usan esa misma FK y filtros por entidad autenticada; no se
introduce una tabla tenants ni se migran las sesiones de toda la plataforma a UUID.
El catálogo sigue global en auth.models; suscripciones/pagos/solicitudes quedan
en tenants.models, sin duplicar Plan/VersionPlan. Tipos web reutilizan el contrato
core/models/plan.models.ts y la pantalla existente de suscripción de la entidad.

La auditoría de CU30 se atribuye a la entidad cuando ya existe. La excepción NULL
se amplía únicamente a `tenant_requests/RECHAZAR_TENANT_REQUEST` (aún sin entidad)
y `tenant_management/ACCESO_DENEGADO`; el CHECK conserva obligatoria la clínica
para eventos clínicos. No es una relajación general de auditoría global.

Decisiones posteriores confirmadas para CU35: mensual por aniversario con ancla
original, [inicio,fin), proporcional por segundos con HALF_UP en BOB. Cambio y
cancelación programados al cierre pagado; cancelación inmediata fuera de alcance.
El bloqueo clínico por cancelación conserva login y facturación del administrador,
sin borrar datos ni añadir controles de consumo CU36. El worker requiere activación
explícita de despliegue; no se ejecuta automáticamente en las pruebas aisladas.

Renovación CU31: aceptar antes del checkout la versión publicada vigente del mismo
plan; fijarla en el pago y aplicarla al nuevo ciclo solo con cobro confirmado.
Cancelación pendiente bloquea renovación; cambio pendiente usa su destino exacto.
No extender fechas ni aplicar condiciones nuevas por una solicitud no pagada.
