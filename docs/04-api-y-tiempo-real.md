# TurnFlow · Contrato de API y tiempo real

Base URL: `/api/v1` · Formato: JSON · Autenticación de operador: `Authorization: Bearer <access_token>`.
La documentación interactiva se genera automáticamente en `/docs` (Swagger) y `/redoc`.

## 1. Convenciones

- Identificadores en UUID; el cliente usa `public_id` opaco.
- Fechas en ISO 8601 UTC.
- Errores con formato uniforme:

```json
{ "error": { "code": "invalid_transition", "message": "No se puede pasar de completed a called", "details": {} } }
```

| HTTP | Código de error | Cuándo |
|---|---|---|
| 400 | `validation_error` | Datos mal formados |
| 401 | `unauthorized` | Token ausente o vencido |
| 403 | `forbidden` | Rol o negocio no corresponde |
| 404 | `not_found` | Recurso inexistente |
| 409 | `invalid_transition` · `already_has_active_ticket` · `business_closed` | Conflictos de estado |
| 429 | `rate_limited` | Demasiadas solicitudes |

## 2. Endpoints públicos (cliente, sin cuenta)

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/public/businesses/{code}` | Info del local: nombre, abierto, servicios, personas en fila |
| POST | `/public/businesses/{code}/tickets` | Toma de turno. Body: `{ service_id, client_name, client_token }` |
| GET | `/public/tickets/{public_id}` | Snapshot: estado, posición, turnos por delante, ETA, `version` |
| POST | `/public/tickets/{public_id}/cancel` | El cliente cancela su turno (requiere `client_token`) |

**Respuesta de ejemplo — `GET /public/tickets/{public_id}`**

```json
{
  "public_id": "k3F9xQ2mP0aLz8",
  "display_code": "A-014",
  "status": "waiting",
  "service": { "id": "…", "name": "Corte" },
  "current_number": "A-011",
  "ahead": 3,
  "estimated_wait_min": 24,
  "station": null,
  "version": 128
}
```

## 3. Autenticación

| Método | Ruta | Descripción |
|---|---|---|
| POST | `/auth/register` | Crea negocio + usuario dueño |
| POST | `/auth/login` | Devuelve `access_token`; el refresh va en cookie `httpOnly` |
| POST | `/auth/refresh` | Rota el refresh y emite nuevo access |
| POST | `/auth/logout` | Invalida el refresh |
| GET | `/auth/me` | Usuario y negocio actuales |

## 4. Panel del operador (requiere JWT)

### Negocio y configuración
| Método | Ruta | Rol |
|---|---|---|
| GET / PATCH | `/operator/business` | owner |
| POST | `/operator/business/open` · `/close` | owner, operator |
| POST | `/operator/business/pause-intake` · `/resume-intake` | owner, operator |
| GET / POST / PATCH / DELETE | `/operator/services` | owner |
| GET / POST / PATCH / DELETE | `/operator/stations` | owner |
| PUT | `/operator/stations/{id}/services` | owner |

### Operación de la fila
| Método | Ruta | Descripción |
|---|---|---|
| GET | `/operator/queue` | Fila actual + turnos en curso + `version` |
| POST | `/operator/stations/{id}/call-next` | Llama el siguiente turno (transacción con `SKIP LOCKED`). `204` si no hay |
| POST | `/operator/tickets/{id}/start` | `called → in_service` |
| POST | `/operator/tickets/{id}/complete` | `in_service → completed` |
| POST | `/operator/tickets/{id}/no-show` | `called → no_show` |
| POST | `/operator/tickets/{id}/requeue` | `called → waiting` (máx. 1) |
| POST | `/operator/tickets/{id}/cancel` | Cancelación por operador |
| POST | `/operator/stations/{id}/pause` · `/resume` | Pausa del puesto |

### Historial y métricas
| Método | Ruta | Descripción |
|---|---|---|
| GET | `/operator/tickets?date=&status=&service_id=` | Historial paginado |
| GET | `/operator/metrics/daily?date=` | Atenciones, tiempo real vs estimado, ausencias |
| GET | `/operator/metrics/range?from=&to=` | Serie por días |

### Demo / simulación
| Método | Ruta | Descripción |
|---|---|---|
| POST | `/demo/simulation/load` | Carga el escenario de simulación (negocio demo) |
| POST | `/demo/simulation/reset` | Limpia los datos demo |
| POST | `/demo/simulation/tick` | Avanza la simulación (opcional) |

### Salud
| Método | Ruta | Descripción |
|---|---|---|
| GET | `/health` · `/health/ready` | Liveness y readiness (comprueba BD) |

## 5. WebSocket

| Endpoint | Audiencia | Autenticación |
|---|---|---|
| `/ws/public/{public_id}` | Cliente | El `public_id` actúa como capacidad; solo recibe su turno y datos agregados |
| `/ws/operator/{business_id}?token=<jwt>` | Operadores | JWT validado al conectar |

### Mensajes servidor → cliente

```json
{
  "type": "ticket.called",
  "business_id": "…",
  "version": 129,
  "timestamp": "2026-12-04T15:32:10Z",
  "payload": {
    "ticket": { "public_id": "…", "display_code": "A-014", "status": "called" },
    "station": { "id": "…", "name": "Silla 2" }
  }
}
```

### Mensajes cliente → servidor
| Tipo | Uso |
|---|---|
| `ping` | Heartbeat; el servidor responde `pong` |
| `resync` | Solicita snapshot completo |

### Reglas de entrega
1. Los eventos se emiten **después del commit**.
2. `version` es monótona por negocio (se incrementa en la misma transacción que el cambio).
3. El cliente aplica el evento solo si `version == local + 1`; si no, hace `resync` por REST.
4. Se limita el número de conexiones por IP y se cierran las inactivas.

## 6. Cliente de tiempo real (Next.js)

Estados del hook `useRealtime`:

| Estado | Comportamiento |
|---|---|
| `connecting` | Abriendo WebSocket |
| `live` | Eventos en vivo; heartbeat activo |
| `degraded` | Polling cada 5–10 s (ajustable con backoff) mientras se reintenta |
| `offline` | Sin red (`navigator.onLine === false`); muestra aviso y reintenta al volver |

Debe mostrarse un indicador discreto del estado de conexión («En vivo» / «Reconectando…»).
