# TurnFlow · Requisitos y alcance del MVP

## 1. Problema que resuelve

En comercios locales, clínicas pequeñas y barberías, las filas físicas generan incomodidad: el cliente no sabe cuánto va a esperar y el negocio no tiene datos de su operación. TurnFlow permite **esperar en cualquier lugar** y **operar con información real**.

## 2. Actores

| Actor | Descripción | Acceso |
|---|---|---|
| **Cliente** | Persona que toma un turno | Web móvil, sin cuenta |
| **Operador** | Atiende y llama turnos | Panel con login |
| **Dueño** | Configura el negocio y ve métricas | Panel con login (rol `owner`) |
| **Visitante demo** | Prueba el proyecto desde el portafolio | Escenario de simulación |

## 3. Requisitos funcionales

### Cliente (vista pública)
| ID | Requisito | Prioridad |
|---|---|---|
| RF-01 | Entrar con enlace o código corto del local | Alta |
| RF-02 | Tomar turno con nombre/alias y servicio | Alta |
| RF-03 | Ver número actual, turnos por delante y tiempo estimado en vivo | Alta |
| RF-04 | Recibir aviso visual (y vibración) al ser llamado | Alta |
| RF-05 | Cancelar su propio turno | Media |
| RF-06 | Recuperar su turno al recargar la página | Alta |
| RF-07 | Ver mensaje claro si el local está cerrado o en pausa | Media |

### Operador y dueño
| ID | Requisito | Prioridad |
|---|---|---|
| RF-10 | Iniciar sesión y cerrar sesión | Alta |
| RF-11 | Ver la fila en vivo | Alta |
| RF-12 | Llamar siguiente, iniciar, finalizar, ausente, reencolar, cancelar | Alta |
| RF-13 | Pausar/reanudar un puesto | Alta |
| RF-14 | Abrir/cerrar el local y pausar la toma de turnos | Media |
| RF-15 | Configurar servicios (nombre, prefijo, duración promedio) | Alta |
| RF-16 | Configurar puestos y los servicios que atiende cada uno | Alta |
| RF-17 | Ver el historial de turnos del día | Media |

### Métricas
| ID | Requisito | Prioridad |
|---|---|---|
| RF-20 | Atenciones completadas del día | Alta |
| RF-21 | Tiempo promedio real vs. estimado | Alta |
| RF-22 | Tasa de ausencias | Alta |

### Demo
| ID | Requisito | Prioridad |
|---|---|---|
| RF-30 | Botón «Cargar escenario de simulación» con fila activa | Alta |
| RF-31 | Restablecer datos demo | Media |

## 4. Requisitos no funcionales

| ID | Categoría | Requisito |
|---|---|---|
| RNF-01 | Rendimiento | Actualización de estado visible en el cliente en **< 1 s** en condiciones normales |
| RNF-02 | Consistencia | Ningún turno puede asignarse a dos puestos ni llamarse dos veces |
| RNF-03 | Resiliencia | Si el WebSocket cae, el cliente sigue actualizado por polling |
| RNF-04 | Usabilidad móvil | Diseño mobile-first; botones táctiles ≥ 44 px; funciona en pantallas de 360 px |
| RNF-05 | Accesibilidad | Contraste AA, navegación por teclado en el panel, `aria-live` para cambios de estado |
| RNF-06 | Ligereza | Página pública < 150 KB de JS inicial (objetivo) |
| RNF-07 | Seguridad | Autenticación JWT, autorización por negocio, rate limiting, validación estricta |
| RNF-08 | Privacidad | El cliente nunca ve nombres de otros clientes |
| RNF-09 | Mantenibilidad | Dominio aislado y probado; CI obligatorio |
| RNF-10 | Idioma | Interfaz en español (preparada para i18n) |

## 5. Historias de usuario (muestra)

- **Como cliente**, quiero ver cuántas personas hay antes que yo, **para** decidir si me da tiempo de hacer una diligencia.
- **Como cliente**, quiero que mi pantalla avise cuando me llaman, **para** no estar pendiente del local.
- **Como operador**, quiero llamar al siguiente con un solo toque, **para** no perder tiempo entre clientes.
- **Como dueño**, quiero ver cuántos clientes no se presentaron, **para** ajustar mi operación.

## 6. Criterios de aceptación clave

1. **Dos operadores** llaman siguiente al mismo tiempo con fila suficiente → reciben **turnos distintos**.
2. Un cliente no puede tener **dos turnos activos** en el mismo local.
3. Una transición no permitida (ej. `completed → called`) devuelve `409`.
4. Si se corta el WebSocket, el cliente muestra «Reconectando…» y **sigue recibiendo actualizaciones** por polling.
5. El escenario de simulación permite recorrer el flujo completo en **menos de 30 segundos**.

## 7. Fuera de alcance del MVP (v2)

- Notificaciones push, SMS o WhatsApp.
- Reservas con hora fija y calendario.
- Multi-sede y roles avanzados.
- Pantalla de TV para sala de espera (modo kiosco).
- Pagos y facturación.
- Escalado horizontal de WebSockets (Redis pub/sub).
- Aplicación móvil nativa para operadores (React Native).

## 8. Riesgos y mitigaciones

| Riesgo | Mitigación |
|---|---|
| Conexiones móviles inestables | Heartbeat, backoff con jitter, polling de respaldo, `version` para resincronizar |
| Abuso (turnos falsos) | Rate limiting, un turno activo por dispositivo, validación de local abierto |
| Alcance excesivo | Mantener el MVP en lo definido; todo lo demás va a v2 |
| Carreras en la fila | Transacciones + `SKIP LOCKED` + pruebas de concurrencia |
| Despliegue gratuito con «cold start» | Mencionarlo en el README; endpoint `health` para despertar el servicio |
