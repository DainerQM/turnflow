"""Límite de intentos en memoria (ventana deslizante).

Límite conocido: vive en el proceso. Con varios workers cada uno cuenta por separado;
en ese caso hay que moverlo a Redis. Detrás de un proxy, request.client.host es la IP
del proxy: habrá que confiar en X-Forwarded-For solo desde proxies conocidos.
"""

import math
import time
from collections import deque
from collections.abc import Awaitable, Callable

from fastapi import Request

from app.core.config import get_settings
from app.core.exceptions import RateLimitedError

MAX_KEYS = 10_000
KEEP_SECONDS = 3600  # ninguna ventana usada supera 1 hora


class RateLimiter:
    def __init__(self, *, enabled: bool = True, clock: Callable[[], float] = time.monotonic):
        self.enabled = enabled
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}

    def peek(self, key: str, limit: int, window: float) -> float | None:
        """Segundos que faltan para poder reintentar, o None si aún hay cupo. No registra."""
        hits = self._hits.get(key)
        if not self.enabled or hits is None:
            return None
        now = self._clock()
        while hits and now - hits[0] >= window:
            hits.popleft()
        if len(hits) >= limit:
            return window - (now - hits[0])
        return None

    def record(self, key: str) -> None:
        if not self.enabled:
            return
        self._hits.setdefault(key, deque()).append(self._clock())
        if len(self._hits) > MAX_KEYS:
            self._cleanup()

    def check(self, key: str, limit: int, window: float) -> float | None:
        """Cuenta un intento. Devuelve None si pasa, o los segundos de espera si se excedió."""
        retry = self.peek(key, limit, window)
        if retry is None:
            self.record(key)
        return retry

    def clear(self, key: str) -> None:
        self._hits.pop(key, None)

    def reset(self) -> None:
        self._hits.clear()

    def _cleanup(self) -> None:
        cutoff = self._clock() - KEEP_SECONDS
        stale = [k for k, hits in self._hits.items() if not hits or hits[-1] < cutoff]
        for key in stale:
            del self._hits[key]


limiter = RateLimiter(enabled=get_settings().rate_limit_enabled)


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "desconocida"


def rate_limited(name: str, limit: int, window_seconds: int) -> Callable[[Request], Awaitable[None]]:
    """Dependencia de FastAPI: máximo `limit` peticiones por IP en `window_seconds`."""

    async def dependency(request: Request) -> None:
        retry = limiter.check(f"{name}:{client_ip(request)}", limit, window_seconds)
        if retry is not None:
            raise RateLimitedError(max(1, math.ceil(retry)))

    return dependency