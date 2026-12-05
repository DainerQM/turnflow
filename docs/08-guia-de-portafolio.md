# TurnFlow · Guía de portafolio, README y entrevista

## 1. Cómo presentar el proyecto

**Frase de una línea (para CV y LinkedIn):**
> TurnFlow: plataforma de turnos y filas virtuales en tiempo real con FastAPI, PostgreSQL y Next.js; evita condiciones de carrera con transacciones y `SKIP LOCKED`, y mantiene la sincronización aun con redes móviles inestables.

**Bullets de CV (elige 3–4):**
- Diseñé una máquina de estados de turnos (6 estados) con transiciones validadas y probadas automáticamente.
- Resolví concurrencia al llamar turnos con `SELECT … FOR UPDATE SKIP LOCKED`, verificado con pruebas de N operadores simultáneos.
- Implementé tiempo real con WebSockets, versionado de eventos, reconexión con backoff y polling de respaldo.
- Desplegué el sistema (Vercel + Render + PostgreSQL) con CI en GitHub Actions.

## 2. Estructura recomendada del README

1. Título, tagline y badges (CI, licencia).
2. **Demo en vivo** (enlace) + credenciales de demo + botón «Cargar escenario de simulación».
3. GIF o video corto.
4. El problema y la solución.
5. Funcionalidades del MVP.
6. **Arquitectura** (diagrama) y stack.
7. **Decisiones técnicas** (máquina de estados, concurrencia, tiempo real).
8. Modelo de datos (ERD).
9. Cómo ejecutarlo localmente (3–5 comandos).
10. Pruebas: cómo correrlas y qué cubren.
11. **Límites y v2** (Redis pub/sub, notificaciones, multi-sede, reservas).

## 3. Guion del video (60–90 s)

| Tiempo | Escena |
|---|---|
| 0–10 s | Problema: «filas físicas, esperas sin información» |
| 10–25 s | Cliente escanea/abre enlace y toma turno en el móvil |
| 25–50 s | Panel del operador llama el turno; el móvil se actualiza al instante (pantalla dividida) |
| 50–65 s | Corte de red simulado → «Reconectando…» → vuelve sincronizado |
| 65–80 s | Métricas del día |
| 80–90 s | Stack y enlace al repositorio |

## 4. Escenario de demo (menos de 30 s para el evaluador)

1. Abrir la demo → clic en **«Cargar escenario de simulación»**.
2. Se abre el panel con una fila activa y un enlace/QR para la vista cliente.
3. Abrir la vista cliente en otra pestaña o móvil.
4. Pulsar **«Llamar siguiente»** y ver el cambio en vivo.

## 5. Preguntas típicas de entrevista y respuesta guía

| Pregunta | Idea de respuesta |
|---|---|
| ¿Cómo evitas que dos operadores llamen el mismo turno? | Transacción con `FOR UPDATE SKIP LOCKED` + índice parcial único como red de seguridad + prueba de concurrencia. |
| ¿Por qué PostgreSQL y no solo lógica en el código? | Las restricciones (`CHECK`, `UNIQUE` parcial) son la última defensa; el código puede tener bugs, la BD garantiza integridad. |
| ¿Qué pasa si se cae el WebSocket? | Heartbeat detecta la caída, el cliente pasa a polling y reintenta con backoff; `version` permite detectar huecos y resincronizar. |
| ¿Por qué emites eventos tras el commit? | Para no notificar estados que luego se revierten. |
| ¿Cómo escalarías a varios servidores? | Redis pub/sub (o `LISTEN/NOTIFY`) para difundir eventos entre workers; sesiones sin estado ya que la verdad está en la BD. |
| ¿Cómo estimas la espera? | Promedio móvil de duraciones reales por servicio, mezclado con el valor configurado, dividido por puestos activos. |
| ¿Cómo proteges la privacidad del cliente? | `public_id` aleatorio, sin cuentas, el canal público solo expone datos agregados y el propio turno. |
| ¿Qué harías distinto? | Notificaciones push, reservas con cupo, multi-sede y modo kiosco. |

## 6. Validación con un negocio real

Un testimonio o captura de uso real vale más que cualquier tecnología del CV.

1. Elegir una barbería, consultorio o tienda cercana.
2. Ofrecer una **prueba gratuita de una semana**.
3. Registrar: turnos gestionados, ausencias, tiempo promedio.
4. Pedir una frase de testimonio y permiso para mencionarlo.
5. Incluir las métricas reales en el README («X turnos en Y días»).

## 7. Checklist final del portafolio

- [ ] Repositorio público con commits ordenados.
- [ ] Demo online sin registro.
- [ ] README con decisiones técnicas y límites.
- [ ] Diagramas visibles en el README.
- [ ] Pruebas en verde con insignia de CI.
- [ ] Video corto enlazado.
- [ ] Capturas móvil y escritorio.
- [ ] Publicación en LinkedIn explicando **una decisión técnica**.
