"""Mensajes que viajan por WebSocket. No llevan datos de personas: solo avisan de que
la fila cambió y con qué versión. Cada pantalla vuelve a pedir su estado por REST."""

import uuid
from datetime import UTC, datetime
from enum import StrEnum


class Reason(StrEnum):
    """Qué fue lo que cambió. Sirve para que la pantalla decida si suena, vibra, etc."""

    TICKET_CREATED = "ticket.created"
    TICKET_CALLED = "ticket.called"
    TICKET_STARTED = "ticket.started"
    TICKET_COMPLETED = "ticket.completed"
    TICKET_NO_SHOW = "ticket.no_show"
    TICKET_REQUEUED = "ticket.requeued"
    TICKET_CANCELLED = "ticket.cancelled"
    STATION_PAUSED = "station.paused"
    STATION_RESUMED = "station.resumed"
    BUSINESS_OPENED = "business.opened"
    BUSINESS_CLOSED = "business.closed"
    INTAKE_PAUSED = "business.intake_paused"
    INTAKE_RESUMED = "business.intake_resumed"
    CONFIG_UPDATED = "config.updated"


QUEUE_UPDATED = "queue.updated"
HELLO = "hello"
PONG = "pong"


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def queue_updated(business_id: uuid.UUID, version: int, reason: Reason | str) -> dict:
    """La fila de un local cambió. `Reason(reason)` rechaza razones mal escritas."""
    return {
        "type": QUEUE_UPDATED,
        "business_id": str(business_id),
        "version": version,
        "reason": Reason(reason).value,
        "timestamp": _now(),
    }


def hello(business_id: uuid.UUID, version: int) -> dict:
    """Primer mensaje tras conectar (y respuesta a un resync): la versión actual."""
    return {
        "type": HELLO,
        "business_id": str(business_id),
        "version": version,
        "timestamp": _now(),
    }


def pong() -> dict:
    return {"type": PONG, "timestamp": _now()}