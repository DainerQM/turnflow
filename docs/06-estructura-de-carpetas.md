# TurnFlow · Estructura de carpetas

Estructura completa del repositorio (monorepo). **Todos los archivos de código están creados y vacíos**, listos para empezar a implementarlos fase por fase.

## 1. Árbol completo

```
turnflow/
├── .github/
│   └── workflows/
│       ├── ci-backend.yml
│       ├── ci-frontend.yml
│       └── e2e.yml
├── backend/
│   ├── alembic/
│   │   ├── versions/
│   │   │   └── .gitkeep
│   │   ├── env.py
│   │   └── script.py.mako
│   ├── app/
│   │   ├── api/
│   │   │   ├── v1/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── auth.py
│   │   │   │   ├── health.py
│   │   │   │   ├── metrics.py
│   │   │   │   ├── operator_business.py
│   │   │   │   ├── operator_queue.py
│   │   │   │   ├── operator_services.py
│   │   │   │   ├── operator_stations.py
│   │   │   │   ├── operator_tickets.py
│   │   │   │   ├── public.py
│   │   │   │   ├── router.py
│   │   │   │   └── simulation.py
│   │   │   ├── __init__.py
│   │   │   └── deps.py
│   │   ├── core/
│   │   │   ├── __init__.py
│   │   │   ├── config.py
│   │   │   ├── constants.py
│   │   │   ├── database.py
│   │   │   ├── exceptions.py
│   │   │   ├── logging.py
│   │   │   ├── rate_limit.py
│   │   │   └── security.py
│   │   ├── models/
│   │   │   ├── __init__.py
│   │   │   ├── base.py
│   │   │   ├── business.py
│   │   │   ├── daily_counter.py
│   │   │   ├── service.py
│   │   │   ├── station.py
│   │   │   ├── station_service.py
│   │   │   ├── ticket.py
│   │   │   ├── ticket_event.py
│   │   │   └── user.py
│   │   ├── realtime/
│   │   │   ├── __init__.py
│   │   │   ├── connection_manager.py
│   │   │   ├── events.py
│   │   │   ├── publisher.py
│   │   │   └── ws_routes.py
│   │   ├── repositories/
│   │   │   ├── __init__.py
│   │   │   ├── business_repository.py
│   │   │   ├── counter_repository.py
│   │   │   ├── metrics_repository.py
│   │   │   ├── service_repository.py
│   │   │   ├── station_repository.py
│   │   │   ├── ticket_event_repository.py
│   │   │   ├── ticket_repository.py
│   │   │   └── user_repository.py
│   │   ├── schemas/
│   │   │   ├── __init__.py
│   │   │   ├── auth.py
│   │   │   ├── business.py
│   │   │   ├── common.py
│   │   │   ├── metrics.py
│   │   │   ├── realtime.py
│   │   │   ├── service.py
│   │   │   ├── station.py
│   │   │   └── ticket.py
│   │   ├── services/
│   │   │   ├── __init__.py
│   │   │   ├── auth_service.py
│   │   │   ├── code_generator.py
│   │   │   ├── metrics_service.py
│   │   │   ├── queue_service.py
│   │   │   ├── simulation_service.py
│   │   │   ├── ticket_service.py
│   │   │   ├── ticket_state_machine.py
│   │   │   └── wait_time_estimator.py
│   │   ├── tasks/
│   │   │   ├── __init__.py
│   │   │   ├── no_show_checker.py
│   │   │   └── scheduler.py
│   │   ├── __init__.py
│   │   └── main.py
│   ├── scripts/
│   │   ├── create_owner.py
│   │   └── seed_demo.py
│   ├── tests/
│   │   ├── concurrency/
│   │   │   ├── __init__.py
│   │   │   ├── test_call_next_concurrency.py
│   │   │   └── test_ticket_number_allocation.py
│   │   ├── integration/
│   │   │   ├── __init__.py
│   │   │   ├── test_auth_api.py
│   │   │   ├── test_authorization.py
│   │   │   ├── test_db_constraints.py
│   │   │   ├── test_metrics_api.py
│   │   │   ├── test_operator_api.py
│   │   │   └── test_public_api.py
│   │   ├── realtime/
│   │   │   ├── __init__.py
│   │   │   ├── test_version_resync.py
│   │   │   └── test_websocket_events.py
│   │   ├── unit/
│   │   │   ├── __init__.py
│   │   │   ├── test_code_generator.py
│   │   │   ├── test_ticket_state_machine.py
│   │   │   └── test_wait_time_estimator.py
│   │   ├── __init__.py
│   │   ├── conftest.py
│   │   └── factories.py
│   ├── .dockerignore
│   ├── .env.example
│   ├── alembic.ini
│   ├── Dockerfile
│   ├── mypy.ini
│   ├── pyproject.toml
│   ├── pytest.ini
│   ├── requirements-dev.txt
│   ├── requirements.txt
│   └── ruff.toml
├── docs/
│   ├── diagrams/
│   │   └── … (8 diagramas .dot + .png)
│   ├── pdf/
│   │   ├── 01-arquitectura.pdf
│   │   ├── 02-diagramas-de-flujo.pdf
│   │   ├── 03-modelo-de-datos.pdf
│   │   ├── 04-api-y-tiempo-real.pdf
│   │   ├── 05-requisitos-y-alcance.pdf
│   │   ├── 06-estructura-de-carpetas.pdf
│   │   ├── 07-plan-de-desarrollo-y-pruebas.pdf
│   │   └── 08-guia-de-portafolio.pdf
│   ├── 01-arquitectura.md
│   ├── 02-diagramas-de-flujo.md
│   ├── 03-modelo-de-datos.md
│   ├── 04-api-y-tiempo-real.md
│   ├── 05-requisitos-y-alcance.md
│   ├── 06-estructura-de-carpetas.md
│   ├── 07-plan-de-desarrollo-y-pruebas.md
│   └── 08-guia-de-portafolio.md
├── frontend/
│   ├── public/
│   │   ├── icons/
│   │   │   ├── icon-192.png
│   │   │   └── icon-512.png
│   │   ├── favicon.ico
│   │   └── manifest.webmanifest
│   ├── src/
│   │   ├── app/
│   │   │   ├── (auth)/
│   │   │   │   ├── login/
│   │   │   │   │   └── page.tsx
│   │   │   │   └── register/
│   │   │   │       └── page.tsx
│   │   │   ├── (public)/
│   │   │   │   ├── b/
│   │   │   │   │   └── [code]/
│   │   │   │   │       └── page.tsx
│   │   │   │   └── t/
│   │   │   │       └── [publicId]/
│   │   │   │           ├── loading.tsx
│   │   │   │           └── page.tsx
│   │   │   ├── dashboard/
│   │   │   │   ├── history/
│   │   │   │   │   └── page.tsx
│   │   │   │   ├── metrics/
│   │   │   │   │   └── page.tsx
│   │   │   │   ├── queue/
│   │   │   │   │   └── page.tsx
│   │   │   │   ├── services/
│   │   │   │   │   └── page.tsx
│   │   │   │   ├── settings/
│   │   │   │   │   └── page.tsx
│   │   │   │   ├── stations/
│   │   │   │   │   └── page.tsx
│   │   │   │   ├── layout.tsx
│   │   │   │   └── page.tsx
│   │   │   ├── error.tsx
│   │   │   ├── globals.css
│   │   │   ├── layout.tsx
│   │   │   ├── loading.tsx
│   │   │   ├── not-found.tsx
│   │   │   └── page.tsx
│   │   ├── components/
│   │   │   ├── common/
│   │   │   │   ├── EmptyState.tsx
│   │   │   │   ├── ErrorState.tsx
│   │   │   │   └── QRCodeBox.tsx
│   │   │   ├── dashboard/
│   │   │   │   ├── CallNextButton.tsx
│   │   │   │   ├── HistoryTable.tsx
│   │   │   │   ├── MetricsCards.tsx
│   │   │   │   ├── QueueBoard.tsx
│   │   │   │   ├── ServiceForm.tsx
│   │   │   │   ├── Sidebar.tsx
│   │   │   │   ├── SimulationButton.tsx
│   │   │   │   ├── StationCard.tsx
│   │   │   │   ├── StationForm.tsx
│   │   │   │   └── TicketRow.tsx
│   │   │   ├── public/
│   │   │   │   ├── BusinessHeader.tsx
│   │   │   │   ├── CalledAlert.tsx
│   │   │   │   ├── ConnectionBadge.tsx
│   │   │   │   ├── QueuePosition.tsx
│   │   │   │   ├── ServicePicker.tsx
│   │   │   │   ├── TakeTicketForm.tsx
│   │   │   │   └── TicketStatusCard.tsx
│   │   │   └── ui/
│   │   │       ├── Badge.tsx
│   │   │       ├── Button.tsx
│   │   │       ├── Card.tsx
│   │   │       ├── Input.tsx
│   │   │       ├── Modal.tsx
│   │   │       ├── Select.tsx
│   │   │       ├── Spinner.tsx
│   │   │       └── Toast.tsx
│   │   ├── hooks/
│   │   │   ├── useAuth.ts
│   │   │   ├── useClientToken.ts
│   │   │   ├── useOnlineStatus.ts
│   │   │   ├── usePolling.ts
│   │   │   ├── useQueue.ts
│   │   │   ├── useRealtime.ts
│   │   │   └── useTicket.ts
│   │   ├── lib/
│   │   │   ├── api/
│   │   │   │   ├── auth.ts
│   │   │   │   ├── client.ts
│   │   │   │   ├── metrics.ts
│   │   │   │   ├── operator.ts
│   │   │   │   └── public.ts
│   │   │   ├── realtime/
│   │   │   │   ├── backoff.ts
│   │   │   │   ├── reducer.ts
│   │   │   │   └── socket.ts
│   │   │   ├── utils/
│   │   │   │   ├── cn.ts
│   │   │   │   ├── format.ts
│   │   │   │   ├── storage.ts
│   │   │   │   └── time.ts
│   │   │   ├── constants.ts
│   │   │   └── env.ts
│   │   ├── providers/
│   │   │   ├── AuthProvider.tsx
│   │   │   └── QueryProvider.tsx
│   │   ├── types/
│   │   │   ├── api.ts
│   │   │   ├── business.ts
│   │   │   ├── metrics.ts
│   │   │   ├── realtime.ts
│   │   │   ├── service.ts
│   │   │   ├── station.ts
│   │   │   └── ticket.ts
│   │   └── middleware.ts
│   ├── tests/
│   │   ├── e2e/
│   │   │   ├── client-takes-ticket.spec.ts
│   │   │   ├── operator-calls-next.spec.ts
│   │   │   └── reconnect.spec.ts
│   │   └── unit/
│   │       ├── backoff.test.ts
│   │       ├── reducer.test.ts
│   │       ├── TicketStatusCard.test.tsx
│   │       └── useRealtime.test.ts
│   ├── .dockerignore
│   ├── .env.example
│   ├── .prettierrc
│   ├── Dockerfile
│   ├── eslint.config.mjs
│   ├── next-env.d.ts
│   ├── next.config.ts
│   ├── package.json
│   ├── playwright.config.ts
│   ├── postcss.config.mjs
│   ├── tailwind.config.ts
│   ├── tsconfig.json
│   └── vitest.config.ts
├── infra/
│   ├── nginx.conf
│   ├── render.yaml
│   └── vercel.json
├── .editorconfig
├── .env.example
├── .gitignore
├── .pre-commit-config.yaml
├── docker-compose.yml
├── LICENSE
├── Makefile
└── README.md
```

## 2. Qué va en cada parte

### Raíz
| Elemento | Propósito |
|---|---|
| `docker-compose.yml` | Levanta PostgreSQL, backend y frontend en local |
| `Makefile` | Atajos: `make up`, `make test`, `make migrate`, `make seed` |
| `.pre-commit-config.yaml` | Lint y tipos antes de cada commit |
| `.github/workflows/` | CI del backend, del frontend y E2E |
| `infra/` | Configuración de despliegue (Render, Vercel, proxy opcional) |
| `docs/` | Documentación (`.md`), PDF y diagramas |

### Backend (`backend/app/`)
| Carpeta | Responsabilidad | Regla |
|---|---|---|
| `core/` | Configuración, conexión a BD, seguridad (JWT/Argon2), excepciones, logging, rate limit | Sin lógica de negocio |
| `models/` | Modelos SQLAlchemy (una tabla por archivo) | Solo estructura y restricciones |
| `schemas/` | Esquemas Pydantic de entrada/salida | Sin acceso a BD |
| `api/` | Dependencias y routers versionados (`v1/`) | Delgados: validan y delegan |
| `services/` | **Dominio**: máquina de estados, cola, estimador, métricas, simulación | `ticket_state_machine.py` es Python puro |
| `repositories/` | Consultas SQL, bloqueos y transacciones | Único lugar con `FOR UPDATE SKIP LOCKED` |
| `realtime/` | Eventos, gestor de conexiones, rutas WebSocket y publicador | Publica solo tras el commit |
| `tasks/` | Tareas de fondo (marcar ausentes por timeout) | Idempotentes |
| `alembic/` | Migraciones versionadas | Nunca editar migraciones aplicadas |
| `scripts/` | Utilidades (`seed_demo.py`, `create_owner.py`) | — |
| `tests/` | `unit/`, `integration/`, `concurrency/`, `realtime/` | Ver doc 07 |

### Frontend (`frontend/src/`)
| Carpeta | Responsabilidad |
|---|---|
| `app/(public)/` | Rutas del cliente: `/b/[code]` (toma de turno) y `/t/[publicId]` (seguimiento en vivo) |
| `app/(auth)/` | Login y registro del operador |
| `app/dashboard/` | Panel: fila, servicios, puestos, historial, métricas, configuración |
| `components/ui/` | Componentes base reutilizables (botón, tarjeta, modal…) |
| `components/public/` | Componentes de la experiencia del cliente |
| `components/dashboard/` | Componentes del panel operativo |
| `hooks/` | `useRealtime` (WebSocket + polling), `useTicket`, `useQueue`, `useAuth`… |
| `lib/api/` | Cliente HTTP tipado por dominio |
| `lib/realtime/` | Socket, backoff exponencial con jitter y reducer de eventos por `version` |
| `lib/utils/` | Utilidades de formato, tiempo, almacenamiento local |
| `types/` | Tipos TypeScript compartidos (espejo de los esquemas del backend) |
| `providers/` | Proveedores de React (TanStack Query, autenticación) |
| `middleware.ts` | Protección de rutas `/dashboard` |
| `public/` | Manifest PWA e iconos |
| `tests/` | `unit/` (Vitest) y `e2e/` (Playwright) |

## 3. Orden sugerido para llenar los archivos

1. `backend/app/services/ticket_state_machine.py` + `tests/unit/test_ticket_state_machine.py`
2. `backend/app/models/*` + migración inicial en `alembic/versions/`
3. `backend/app/repositories/ticket_repository.py` + `tests/concurrency/test_call_next_concurrency.py`
4. `backend/app/api/v1/*` (auth → operador → público)
5. `backend/app/realtime/*`
6. `frontend/src/lib/*` y `hooks/useRealtime.ts`
7. `frontend/src/app/(public)/*` y luego `dashboard/*`
8. Simulación, métricas y despliegue

## 4. Convenciones

- **Python:** `snake_case`, tipado estricto, un modelo/repositorio por archivo.
- **TypeScript:** componentes en `PascalCase`, hooks con prefijo `use`, tipos explícitos en `types/`.
- **Commits:** `feat:`, `fix:`, `test:`, `docs:`, `refactor:`, `chore:`.
- **Ramas:** `main` (estable) y ramas cortas `feat/...`.
