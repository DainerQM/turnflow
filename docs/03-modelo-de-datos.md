# TurnFlow · Modelo de datos

Base de datos: **PostgreSQL 16**. Migraciones con **Alembic**. Zona horaria: se guarda todo en `timestamptz` (UTC) y se muestra en la zona del negocio.

## 1. Diagrama entidad-relación

![ERD](diagrams/07-erd.png)

## 2. Tablas

### `businesses`
| Columna | Tipo | Notas |
|---|---|---|
| `id` | `uuid` PK | |
| `code` | `varchar(8)` UNIQUE | Código corto público (ej. `BARB42`) |
| `name` | `varchar(120)` | |
| `slug` | `varchar(120)` UNIQUE | |
| `timezone` | `varchar(50)` | Ej. `America/Bogota` |
| `is_open` | `boolean` | Default `false` |
| `accepts_tickets` | `boolean` | Permite pausar la entrada de turnos |
| `queue_version` | `bigint` | Contador para eventos en tiempo real |
| `created_at` | `timestamptz` | |

### `users` (operadores y dueños)
| Columna | Tipo | Notas |
|---|---|---|
| `id` | `uuid` PK | |
| `business_id` | `uuid` FK → businesses | |
| `email` | `citext` UNIQUE | |
| `password_hash` | `text` | Argon2 |
| `role` | `varchar(16)` | `CHECK IN ('owner','operator')` |
| `is_active` | `boolean` | |

### `services`
| Columna | Tipo | Notas |
|---|---|---|
| `id` | `uuid` PK | |
| `business_id` | `uuid` FK | |
| `name` | `varchar(80)` | Corte, consulta, entrega… |
| `prefix` | `varchar(3)` | Letra del turno (A, B…) |
| `avg_duration_min` | `integer` | `CHECK > 0`; duración configurada |
| `is_active` | `boolean` | |
| | | `UNIQUE (business_id, prefix)` |

### `stations` (puestos)
| Columna | Tipo | Notas |
|---|---|---|
| `id` | `uuid` PK | |
| `business_id` | `uuid` FK | |
| `name` | `varchar(60)` | Silla 1, Consultorio A… |
| `status` | `varchar(16)` | `CHECK IN ('available','busy','paused','offline')` |
| `operator_id` | `uuid` FK → users, null | Operador activo en el puesto |

### `station_services` (N:M)
`station_id` + `service_id` como clave primaria compuesta. Define qué servicios atiende cada puesto.

### `tickets`
| Columna | Tipo | Notas |
|---|---|---|
| `id` | `uuid` PK | |
| `public_id` | `varchar(22)` UNIQUE | Aleatorio, no secuencial (URL del cliente) |
| `business_id` | `uuid` FK | |
| `service_id` | `uuid` FK | |
| `station_id` | `uuid` FK, null | Se asigna al llamar |
| `service_date` | `date` | Fecha local del negocio |
| `ticket_number` | `integer` | Consecutivo por negocio/servicio/día |
| `display_code` | `varchar(8)` | Ej. `A-014` |
| `client_name` | `varchar(60)` | Nombre o alias |
| `client_token` | `varchar(64)` | Identifica el dispositivo |
| `status` | `varchar(16)` | `CHECK IN ('waiting','called','in_service','completed','no_show','cancelled')` |
| `priority` | `smallint` | Default 0 (mayor = antes) |
| `requeue_count` | `smallint` | `CHECK <= 1` |
| `created_at` / `called_at` / `started_at` / `finished_at` | `timestamptz` | |
| `estimated_wait_min` | `integer` | Estimado al crear |
| `version` | `integer` | Control optimista |

### `ticket_events` (auditoría)
Registra cada transición: `ticket_id`, `from_status`, `to_status`, `actor_type` (`client|operator|system`), `actor_id`, `created_at`. Es la base de las métricas y del historial.

### `daily_counters`
Clave `(business_id, service_id, date)` y `last_number`. Permite asignar el siguiente número **de forma atómica**:

```sql
INSERT INTO daily_counters (business_id, service_id, date, last_number)
VALUES (:b, :s, :d, 1)
ON CONFLICT (business_id, service_id, date)
DO UPDATE SET last_number = daily_counters.last_number + 1
RETURNING last_number;
```

## 3. Restricciones de integridad (las que se defienden en entrevista)

| Regla | Mecanismo |
|---|---|
| Estados válidos | `CHECK (status IN (...))` |
| Número de turno único por día | `UNIQUE (business_id, service_id, service_date, ticket_number)` |
| Un cliente, un solo turno activo por negocio | Índice parcial único: `UNIQUE (business_id, client_token) WHERE status IN ('waiting','called','in_service')` |
| Un puesto atiende un solo turno a la vez | Índice parcial único: `UNIQUE (station_id) WHERE status IN ('called','in_service')` |
| Coherencia de fechas | `CHECK (called_at IS NULL OR called_at >= created_at)` (y análogos) |
| Reencolar máximo una vez | `CHECK (requeue_count <= 1)` |

## 4. Índices recomendados

| Índice | Uso |
|---|---|
| `(business_id, status, priority DESC, created_at)` parcial `WHERE status='waiting'` | Encontrar el siguiente turno |
| `(business_id, service_date)` | Métricas del día |
| `(public_id)` | Pantalla del cliente |
| `(ticket_id, created_at)` en `ticket_events` | Historial |

## 5. Consulta de «llamar siguiente»

```sql
SELECT t.id
FROM tickets t
WHERE t.business_id = :business_id
  AND t.status = 'waiting'
  AND t.service_id = ANY(:service_ids)   -- servicios del puesto
ORDER BY t.priority DESC, t.created_at
FOR UPDATE SKIP LOCKED
LIMIT 1;
```

## 6. Cálculo del tiempo estimado de espera

```
espera_estimada = Σ duración_estimada(turnos por delante) / puestos_activos
```

- `duración_estimada(servicio)` = mezcla entre `avg_duration_min` configurado y el **promedio móvil real** de los últimos N turnos `completed` del mismo servicio.
- Se recalcula al consultar y se emite en `queue.updated`.

## 7. Métricas (derivadas de `tickets` y `ticket_events`)

| Métrica | Cálculo |
|---|---|
| Atenciones del día | `COUNT(*) WHERE status='completed' AND service_date = hoy` |
| Duración real promedio | `AVG(finished_at - started_at)` |
| Tiempo estimado vs real | `estimated_wait_min` vs `started_at - created_at` |
| Tasa de ausencias | `no_show / (completed + no_show)` |
| Espera promedio | `AVG(called_at - created_at)` |

## 8. Datos de simulación (seed)

El botón **«Cargar escenario de simulación»** crea, para un negocio demo: 3 servicios, 2 puestos y entre 8 y 12 turnos en estados variados, para probar el flujo completo en menos de 30 segundos. Debe poder ejecutarse repetidamente (idempotente) y limpiar los datos demo previos.
