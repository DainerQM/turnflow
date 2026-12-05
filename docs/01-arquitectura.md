# TurnFlow · Arquitectura del sistema

> Plataforma de gestión de turnos, filas virtuales y reservas en tiempo real para negocios con atención presencial (barberías, clínicas pequeñas, comercios).

## 1. Objetivo y alcance

TurnFlow permite que un negocio gestione su fila desde un panel, mientras los clientes toman turno y siguen su posición desde el navegador del móvil, **sin instalar ninguna app**.

**Principios de diseño**

| Principio | Qué implica |
|---|---|
| Mobile-first y ligero | El cliente final solo necesita un enlace o código corto. Sin cuenta, sin descarga. |
| Consistencia primero | La base de datos es la fuente de verdad; las reglas críticas viven en transacciones y restricciones. |
| Tiempo real con degradación | WebSocket como camino principal; polling como respaldo ante redes móviles inestables. |
| Dominio aislado | La máquina de estados y la lógica de cola no dependen de FastAPI ni de SQLAlchemy (se prueban solas). |
| Simple de operar | Un solo servicio backend y una base de datos. Sin Redis ni colas en el MVP. |

## 2. Stack tecnológico

| Capa | Tecnología | Motivo |
|---|---|---|
| Frontend | **Next.js 15** (App Router) + **React 19** + **TypeScript** | Estándar de la industria, SSR para la página pública, rutas claras. |
| Estilos | **Tailwind CSS** | Diseño mobile-first rápido y consistente. |
| Estado de servidor | **TanStack Query** | Caché, reintentos, invalidación y estados optimistas. |
| Tiempo real (cliente) | WebSocket nativo + hook propio | Control total de reconexión, heartbeat y polling de respaldo. |
| Backend | **FastAPI** (Python 3.12) | Rendimiento async, validación con Pydantic, OpenAPI automático. |
| ORM / migraciones | **SQLAlchemy 2.0 async** + **Alembic** | Modelado explícito y migraciones versionadas. |
| Base de datos | **PostgreSQL 16** | Transacciones, `FOR UPDATE SKIP LOCKED`, índices parciales y `CHECK`. |
| Autenticación | JWT (access corto) + refresh en cookie `httpOnly` | Solo para operadores y dueños; el cliente no tiene cuenta. |
| Pruebas | **pytest** + pytest-asyncio + httpx · **Vitest** + Testing Library · **Playwright** (E2E) | Cobertura por capas. |
| Despliegue | Vercel (frontend) · Render/Railway/Fly.io (backend + Postgres) | Planes gratuitos o baratos, ideal para portafolio. |

## 3. Vista general

![Arquitectura general](diagrams/01-arquitectura.png)

### Componentes

**Frontend (Next.js)**
- **Rutas públicas** (`/b/[code]`, `/t/[publicId]`): entrada del cliente, toma de turno y pantalla en vivo.
- **Panel del operador** (`/dashboard/*`): fila en vivo, acciones rápidas, configuración y métricas.
- **Cliente de tiempo real**: hook `useRealtime` que gestiona WebSocket, heartbeat, reconexión con backoff y polling de respaldo.

**Backend (FastAPI)**
- **Capa API**: routers REST versionados (`/api/v1`) con esquemas Pydantic. Solo valida entrada y delega.
- **Gateway WebSocket**: endpoints `/ws/public/{publicId}` y `/ws/operator/{businessId}`.
- **Capa de dominio (services)**: máquina de estados del turno, asignación de cola, estimador de espera, métricas y simulación.
- **Repositorios**: acceso a datos con SQLAlchemy; aquí viven las consultas con bloqueo (`FOR UPDATE SKIP LOCKED`).
- **Connection Manager**: mantiene en memoria las conexiones agrupadas por "sala" (un negocio = una sala) y difunde eventos.

**PostgreSQL**
- Fuente de verdad. Aplica integridad con `CHECK`, `UNIQUE` e índices parciales, además de transacciones para las mutaciones concurrentes.

## 4. Arquitectura en capas del backend

```
HTTP/WS request
   │
   ▼
 api/        → routers, dependencias (auth, db session), serialización
   │
   ▼
 services/   → reglas de negocio (state machine, queue, wait estimator)
   │
   ▼
 repositories/ → consultas SQL, bloqueos, transacciones
   │
   ▼
 PostgreSQL
```

Reglas de dependencia: `api → services → repositories → models`. **Nunca al revés.** La máquina de estados (`ticket_state_machine.py`) es Python puro, sin imports de framework.

## 5. Decisiones arquitectónicas clave (ADR resumidos)

### ADR-01 · Monolito modular en lugar de microservicios
**Decisión:** un único servicio FastAPI organizado por capas y módulos.
**Razón:** el MVP no justifica la complejidad operativa de varios servicios. La separación por capas permite extraer módulos después.

### ADR-02 · PostgreSQL como árbitro de concurrencia
**Decisión:** las colisiones al llamar turnos se evitan con transacciones y `SELECT … FOR UPDATE SKIP LOCKED`, no con locks en memoria.
**Razón:** funciona con varios operadores y varios procesos, y es verificable con pruebas de concurrencia. Ver `05-llamar-siguiente`.

### ADR-03 · WebSocket nativo con polling de respaldo
**Decisión:** WebSockets de FastAPI, con `version` incremental por negocio en cada evento y snapshot REST para resincronizar.
**Razón:** evita depender de un servicio externo y permite detectar eventos perdidos. Si el WebSocket cae, el cliente pasa a polling sin perder consistencia.

### ADR-04 · Cliente anónimo con identificador opaco
**Decisión:** el cliente no tiene cuenta. Recibe un `public_id` aleatorio (no secuencial) y un `client_token` guardado en el dispositivo.
**Razón:** cero fricción y sin exponer datos de otros clientes. Un `client_token` solo puede tener un turno activo por negocio.

### ADR-05 · Eventos publicados después del commit
**Decisión:** nunca se emite un evento por WebSocket antes de que la transacción confirme.
**Razón:** evita que el cliente vea estados que luego se revierten.

### ADR-06 · Multi-tenant por `business_id`
**Decisión:** todas las tablas de negocio llevan `business_id` y todas las consultas lo filtran.
**Razón:** permite varios negocios en la misma instancia (y multi-sede en una v2) sin cambiar el modelo.

## 6. Seguridad

- Contraseñas con **Argon2** (o bcrypt).
- JWT de acceso de vida corta (≈15 min); refresh token rotativo en cookie `httpOnly`, `Secure`, `SameSite=Lax`.
- Autorización por rol (`owner`, `operator`) y verificación de pertenencia: un operador solo toca recursos de su `business_id`.
- Rate limiting en creación de turnos (por IP y por `client_token`) para evitar abuso.
- Validación estricta con Pydantic; consultas parametrizadas (sin SQL concatenado).
- CORS restringido al dominio del frontend; secretos solo por variables de entorno.
- El canal WebSocket público solo envía datos agregados y los del propio turno; nunca nombres de otros clientes.

## 7. Observabilidad

- Logging estructurado (JSON) con `request_id`.
- Endpoint `GET /api/v1/health` (liveness) y `/health/ready` (verifica base de datos).
- Contadores básicos: conexiones WebSocket activas, turnos creados/llamados, errores 5xx.

## 8. Escalabilidad y límites conocidos

| Límite del MVP | Mitigación en v2 |
|---|---|
| WebSockets en memoria → solo **un proceso/worker** | Redis pub/sub o `LISTEN/NOTIFY` de PostgreSQL para difundir entre workers |
| Notificaciones solo dentro de la página | Web Push / WhatsApp / SMS |
| Un solo negocio por operador | Multi-sede y roles avanzados |
| Estimador simple (promedio móvil) | Modelo por franja horaria y por servicio |
| Sin reservas con hora fija | Módulo de citas con cupos |

> Documentar estos límites en el README demuestra que entiendes dónde termina tu diseño.

## 9. Despliegue

![Despliegue](diagrams/08-despliegue.png)

- **Frontend** en Vercel, desplegado desde `main`.
- **Backend** en un único servicio con **1 worker** (por los WebSockets en memoria) y migraciones con `alembic upgrade head` en cada despliegue.
- **PostgreSQL** gestionado (Neon, Supabase o el del proveedor).
- **CI** con GitHub Actions: lint, tipos, pruebas del backend y frontend.

## 10. Variables de entorno principales

| Variable | Dónde | Descripción |
|---|---|---|
| `DATABASE_URL` | backend | Cadena asyncpg de PostgreSQL |
| `JWT_SECRET` | backend | Clave de firma de tokens |
| `ACCESS_TOKEN_MINUTES` | backend | Duración del access token |
| `CORS_ORIGINS` | backend | Orígenes permitidos |
| `NEXT_PUBLIC_API_URL` | frontend | URL base de la API REST |
| `NEXT_PUBLIC_WS_URL` | frontend | URL base de WebSocket |
