# TurnFlow · Plan de desarrollo, pruebas y despliegue

## 1. Plan por fases (≈ 8–10 semanas, ritmo parcial)

| Fase | Semanas | Entregable | Criterio de «hecho» |
|---|---|---|---|
| **0. Fundaciones** | 1 | Repo, Docker Compose con Postgres, FastAPI y Next.js arrancando, CI básico | `docker compose up` levanta todo; CI en verde |
| **1. Dominio y datos** | 2 | Modelos, migraciones, máquina de estados, `daily_counters` | Pruebas unitarias de transiciones pasan |
| **2. API del operador** | 3–4 | Auth, servicios, puestos, call-next transaccional | Prueba de concurrencia pasa |
| **3. Vista pública** | 5 | Toma de turno y pantalla de seguimiento (REST + snapshot) | Flujo cliente completo sin tiempo real |
| **4. Tiempo real** | 6 | WebSocket, `version`, reconexión, polling de respaldo | Prueba de caída/reconexión pasa |
| **5. Panel y métricas** | 7 | Panel operativo, métricas del día, historial | Criterios RF-10 a RF-22 |
| **6. Demo y pulido** | 8 | Simulación, accesibilidad, rendimiento móvil | Flujo demo < 30 s |
| **7. Despliegue y portafolio** | 9–10 | Deploy, README, video, capturas | Demo online pública |

> **Regla de oro:** no avances de fase sin que las pruebas de la fase anterior estén en verde.

## 2. Estrategia de pruebas

### Pirámide

| Nivel | Herramienta | Qué se prueba |
|---|---|---|
| Unitarias (dominio) | pytest | Máquina de estados, estimador de espera, generador de códigos |
| Integración (API + BD) | pytest + httpx + Postgres real | Endpoints, restricciones de BD, autorización |
| **Concurrencia** | pytest + `asyncio.gather` | N operadores llamando a la vez → sin duplicados |
| Tiempo real | pytest (WebSocket test client) | Orden de eventos, `version`, resincronización |
| Frontend (unidad) | Vitest + Testing Library | Hook `useRealtime`, componentes de fila y turno |
| E2E | Playwright | Cliente toma turno ↔ operador lo llama ↔ cliente ve el cambio |

### Casos imprescindibles

1. **Transiciones válidas e inválidas** (tabla completa, parametrizada).
2. **Doble llamado simultáneo:** 5 operadores, 3 turnos → exactamente 3 llamados, 2 respuestas `204`, ningún turno repetido.
3. **Un turno activo por cliente:** segundo intento → `409 already_has_active_ticket`.
4. **Un puesto, un turno:** intentar llamar a un puesto ocupado → rechazado por la regla y por el índice parcial.
5. **Reconexión:** el cliente pierde el WebSocket, se pierden eventos, vuelve y queda consistente tras `resync`.
6. **Autorización:** un operador de otro negocio recibe `403/404`.
7. **Local cerrado:** no se aceptan turnos.

### Prueba de concurrencia (esquema, sin código)
1. Crear 3 turnos `waiting` y 5 puestos.
2. Lanzar 5 llamadas a `call-next` simultáneas.
3. Verificar: 3 turnos en `called`, cada uno con un puesto distinto, 2 respuestas sin turno, y filas coherentes en `ticket_events`.

## 3. Calidad de código

| Área | Herramientas |
|---|---|
| Python | `ruff` (lint + formato), `mypy` (tipos), `pytest-cov` |
| TypeScript | ESLint, Prettier, `tsc --noEmit` |
| Commits | Convencionales (`feat:`, `fix:`, `test:`, `docs:`) |
| Hooks | `pre-commit` para lint y tipos |

## 4. Integración continua (GitHub Actions)

Jobs en cada *push* y *pull request*:

1. **backend:** servicio Postgres → instalar dependencias → `ruff` → `mypy` → `pytest`.
2. **frontend:** instalar → ESLint → `tsc` → Vitest → build.
3. **e2e (opcional/nocturno):** Playwright contra Docker Compose.

## 5. Entornos

| Entorno | Backend | Frontend | BD |
|---|---|---|---|
| Local | `uvicorn --reload` o Docker | `next dev` | Postgres en Docker |
| Pruebas/CI | pytest | Vitest / build | Postgres de servicio |
| Producción | Render/Railway/Fly (1 worker) | Vercel | Postgres gestionado |

## 6. Checklist de despliegue

- [ ] Variables de entorno configuradas (`DATABASE_URL`, `JWT_SECRET`, `CORS_ORIGINS`, `NEXT_PUBLIC_*`).
- [ ] `alembic upgrade head` ejecutado en el despliegue.
- [ ] Backend con **un solo worker** (WebSockets en memoria).
- [ ] HTTPS/WSS activos.
- [ ] CORS restringido al dominio del frontend.
- [ ] `GET /health/ready` responde OK.
- [ ] Escenario demo cargable en producción.
- [ ] Manifest PWA e iconos presentes.

## 7. Definición de «terminado» del MVP

- Todos los requisitos de prioridad **Alta** implementados.
- Pruebas de dominio, integración y concurrencia en verde en CI.
- Demo online con escenario de simulación.
- README con diagramas, decisiones y límites.
- Video de 60–90 s grabado.
