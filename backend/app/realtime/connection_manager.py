"""Salas de conexiones WebSocket, una por local. Vive en la memoria del proceso.

Límite conocido: con varios workers cada uno tiene sus propias salas, y un aviso solo llega
a quienes estén conectados a ESE worker. Para escalar hace falta un bus compartido
(Redis pub/sub o LISTEN/NOTIFY de PostgreSQL). En el MVP se despliega un solo worker.
"""

import asyncio
import contextlib
import logging
import uuid

logger = logging.getLogger(__name__)

MAX_PER_BUSINESS = 500
SEND_TIMEOUT_SECONDS = 5.0
CLOSE_TIMEOUT_SECONDS = 1.0
CLOSE_SLOW_CLIENT = 4410  # código de cierre propio: "demasiado lento o caído, reconecta"


class ConnectionManager:
    def __init__(
        self,
        *,
        max_per_business: int = MAX_PER_BUSINESS,
        send_timeout: float = SEND_TIMEOUT_SECONDS,
    ) -> None:
        self.max_per_business = max_per_business
        self.send_timeout = send_timeout
        self._rooms: dict[uuid.UUID, set] = {}
        self._tasks: set[asyncio.Task] = set()

    # ---------- salas ----------

    def has_room(self, business_id: uuid.UUID) -> bool:
        """¿Cabe otra conexión en ese local? Evita que un solo local agote el servidor."""
        return len(self._rooms.get(business_id, ())) < self.max_per_business

    def add(self, business_id: uuid.UUID, websocket) -> None:
        self._rooms.setdefault(business_id, set()).add(websocket)

    def remove(self, business_id: uuid.UUID, websocket) -> None:
        sockets = self._rooms.get(business_id)
        if sockets is None:
            return
        sockets.discard(websocket)
        if not sockets:
            del self._rooms[business_id]

    def count(self, business_id: uuid.UUID | None = None) -> int:
        if business_id is not None:
            return len(self._rooms.get(business_id, ()))
        return sum(len(sockets) for sockets in self._rooms.values())

    def reset(self) -> None:
        self._rooms.clear()

    # ---------- envío ----------

    async def _send(self, business_id: uuid.UUID, websocket, message: dict) -> None:
        try:
            await asyncio.wait_for(websocket.send_json(message), timeout=self.send_timeout)
        except Exception:
            # Cliente caído o demasiado lento: se le saca de la sala y se cierra su conexión,
            # para que el navegador reconecte y se resincronice en vez de quedarse sin avisos.
            logger.debug("Conexión descartada de la sala %s", business_id)
            self.remove(business_id, websocket)
            with contextlib.suppress(Exception):
                await asyncio.wait_for(
                    websocket.close(code=CLOSE_SLOW_CLIENT), timeout=CLOSE_TIMEOUT_SECONDS
                )

    async def broadcast(self, business_id: uuid.UUID, message: dict) -> None:
        """Envía a todos los de la sala a la vez: un cliente lento no retrasa a los demás."""
        sockets = list(self._rooms.get(business_id, ()))
        if sockets:
            await asyncio.gather(*(self._send(business_id, ws, message) for ws in sockets))

    def publish(self, business_id: uuid.UUID, message: dict) -> None:
        """Envía en segundo plano: la petición HTTP no espera a nadie."""
        if not self._rooms.get(business_id):
            return  # nadie escuchando: ni se crea la tarea
        task = asyncio.get_running_loop().create_task(self.broadcast(business_id, message))
        self._tasks.add(task)  # sin esta referencia, Python podría descartar la tarea a medias
        task.add_done_callback(self._tasks.discard)

    async def drain(self) -> None:
        """Espera a que terminen los envíos en curso (lo usan las pruebas y el apagado)."""
        if self._tasks:
            await asyncio.gather(*list(self._tasks), return_exceptions=True)


# Una sola instancia para toda la aplicación.
manager = ConnectionManager()