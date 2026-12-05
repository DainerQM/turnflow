# TurnFlow · Diagramas de flujo

Este documento reúne los flujos principales del sistema. Cada diagrama tiene su fuente `.dot` (Graphviz) en `docs/diagrams/`.

## 1. Máquina de estados del turno

![Estados del turno](diagrams/02-estados-turno.png)

### Tabla de transiciones válidas

| Desde | Hacia | Quién la dispara | Condición |
|---|---|---|---|
| *(nuevo)* | `waiting` | Cliente | Negocio abierto y aceptando turnos; el cliente no tiene otro turno activo |
| `waiting` | `called` | Operador | Se asigna a un puesto que atiende ese servicio |
| `waiting` | `cancelled` | Cliente u operador | — |
| `called` | `in_service` | Operador | El cliente se presentó |
| `called` | `no_show` | Operador o sistema | No se presentó (timeout configurable, ej. 3 min) |
| `called` | `waiting` | Operador | Reencolar; máximo 1 vez (`requeue_count`) |
| `called` | `cancelled` | Operador | — |
| `in_service` | `completed` | Operador | Registra `finished_at` y duración real |
| `in_service` | `cancelled` | Operador | Caso excepcional |

**Estados terminales:** `completed`, `no_show`, `cancelled`. Desde ellos no hay transiciones.
Cualquier transición no listada se rechaza con error `409 invalid_transition`.

> **Nota sobre «pausa»:** la pausa es un estado del **puesto** (`stations.status = paused`), no del turno. Un puesto en pausa no puede llamar turnos.

## 2. Flujo del cliente (móvil)

![Flujo del cliente](diagrams/03-flujo-cliente.png)

**Puntos clave**
- Entra por enlace (`/b/{code}`) o código corto, sin registro.
- Si ya tiene un turno activo en ese local, se le redirige a él (evita duplicados).
- La pantalla en vivo muestra: número actual, turnos por delante y tiempo estimado.
- Al ser llamado recibe aviso visual, vibración (`navigator.vibrate`) y el puesto asignado.

## 3. Flujo del operador

![Flujo del operador](diagrams/04-flujo-operador.png)

**Puntos clave**
- Acciones rápidas: llamar siguiente, iniciar, finalizar, ausente, reencolar, pausar puesto, cancelar.
- Todo cambio se refleja en las pantallas de clientes y de otros operadores mediante eventos.
- Los botones usan estado optimista, con reversión si el servidor rechaza la acción.

## 4. Llamar siguiente turno (sección crítica)

![Llamar siguiente](diagrams/05-llamar-siguiente.png)

**Por qué es la pieza central**
- Dos operadores pueden pulsar «Llamar siguiente» al mismo tiempo.
- `FOR UPDATE SKIP LOCKED` hace que cada transacción tome una fila **distinta** sin esperar ni duplicar.
- El evento se publica **solo después del `COMMIT`**.
- Se cubre con una prueba de concurrencia: N operadores simultáneos → N turnos distintos, cero duplicados.

## 5. Tiempo real con degradación

![Tiempo real](diagrams/06-tiempo-real.png)

**Mecanismo de consistencia**
1. El cliente obtiene un **snapshot** REST con `version = N`.
2. Abre el WebSocket y recibe eventos con `version` creciente por negocio.
3. Si llega una versión distinta de `N + 1`, hay un hueco → vuelve a pedir el snapshot.
4. Si el WebSocket cae → polling cada 5–10 s mientras reintenta con backoff exponencial y jitter.
5. Heartbeat ping/pong cada ~25 s para detectar conexiones muertas (frecuente en datos móviles).

## 6. Catálogo de eventos en tiempo real

| Evento | Destinatarios | Contenido |
|---|---|---|
| `ticket.created` | Operadores | Turno nuevo en espera |
| `ticket.called` | Operadores + el cliente dueño | Turno, puesto asignado |
| `ticket.updated` | Operadores + el cliente dueño | Cambio de estado |
| `queue.updated` | Todos (público) | Número actual, personas en fila, ETA base |
| `station.updated` | Operadores | Cambio de estado del puesto |
| `business.updated` | Todos | Abierto/cerrado, pausa de turnos |

Todos los eventos incluyen `version`, `type`, `business_id`, `timestamp` y `payload`.
