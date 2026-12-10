import asyncio
import time
import uuid

import pytest

from app.realtime.connection_manager import CLOSE_SLOW_CLIENT, ConnectionManager

BIZ_A = uuid.uuid4()
BIZ_B = uuid.uuid4()


class FakeSocket:
    """Un WebSocket de mentira: guarda lo que le envían y puede fallar o ser lento."""

    def __init__(self, *, fail: bool = False, delay: float = 0.0):
        self.fail = fail
        self.delay = delay
        self.sent: list[dict] = []
        self.closed_with: int | None = None

    async def send_json(self, data):
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.fail:
            raise RuntimeError("conexión caída")
        self.sent.append(data)

    async def close(self, code: int = 1000):
        self.closed_with = code


@pytest.fixture
def manager():
    return ConnectionManager()


async def test_broadcast_reaches_everyone_in_the_room(manager):
    first, second = FakeSocket(), FakeSocket()
    manager.add(BIZ_A, first)
    manager.add(BIZ_A, second)

    await manager.broadcast(BIZ_A, {"n": 1})

    assert first.sent == [{"n": 1}]
    assert second.sent == [{"n": 1}]


async def test_other_rooms_receive_nothing(manager):
    mine, theirs = FakeSocket(), FakeSocket()
    manager.add(BIZ_A, mine)
    manager.add(BIZ_B, theirs)

    await manager.broadcast(BIZ_A, {"n": 1})

    assert mine.sent == [{"n": 1}]
    assert theirs.sent == []


async def test_removed_sockets_stop_receiving_and_empty_rooms_disappear(manager):
    socket = FakeSocket()
    manager.add(BIZ_A, socket)
    manager.remove(BIZ_A, socket)

    await manager.broadcast(BIZ_A, {"n": 1})

    assert socket.sent == []
    assert manager.count(BIZ_A) == 0
    assert BIZ_A not in manager._rooms
    manager.remove(BIZ_A, socket)  # quitar dos veces no es un error


async def test_counts_per_business_and_in_total(manager):
    manager.add(BIZ_A, FakeSocket())
    manager.add(BIZ_A, FakeSocket())
    manager.add(BIZ_B, FakeSocket())

    assert manager.count(BIZ_A) == 2
    assert manager.count(BIZ_B) == 1
    assert manager.count() == 3
    assert manager.count(uuid.uuid4()) == 0


async def test_a_dead_socket_is_dropped_and_closed_without_affecting_the_others(manager):
    dead, alive = FakeSocket(fail=True), FakeSocket()
    manager.add(BIZ_A, dead)
    manager.add(BIZ_A, alive)

    await manager.broadcast(BIZ_A, {"n": 1})

    assert alive.sent == [{"n": 1}]
    assert dead.closed_with == CLOSE_SLOW_CLIENT
    assert manager.count(BIZ_A) == 1


async def test_a_slow_socket_does_not_hold_back_the_others():
    manager = ConnectionManager(send_timeout=0.05)
    slow, fast = FakeSocket(delay=1.0), FakeSocket()
    manager.add(BIZ_A, slow)
    manager.add(BIZ_A, fast)

    started = time.monotonic()
    await manager.broadcast(BIZ_A, {"n": 1})
    elapsed = time.monotonic() - started

    assert elapsed < 0.5  # no esperó el segundo completo del cliente lento
    assert fast.sent == [{"n": 1}]
    assert slow.sent == []
    assert slow.closed_with == CLOSE_SLOW_CLIENT
    assert manager.count(BIZ_A) == 1


async def test_a_room_has_a_connection_limit():
    manager = ConnectionManager(max_per_business=2)
    first, second = FakeSocket(), FakeSocket()
    assert manager.has_room(BIZ_A)
    manager.add(BIZ_A, first)
    manager.add(BIZ_A, second)

    assert manager.has_room(BIZ_A) is False
    assert manager.has_room(BIZ_B) is True  # el límite es por local
    manager.remove(BIZ_A, first)
    assert manager.has_room(BIZ_A) is True


async def test_publish_sends_in_the_background_and_drain_waits_for_it(manager):
    socket = FakeSocket()
    manager.add(BIZ_A, socket)

    manager.publish(BIZ_A, {"n": 1})
    await manager.drain()

    assert socket.sent == [{"n": 1}]
    assert manager._tasks == set()


async def test_publish_without_listeners_creates_no_tasks(manager):
    manager.publish(BIZ_A, {"n": 1})
    assert manager._tasks == set()


async def test_a_failing_background_send_never_raises(manager):
    manager.add(BIZ_A, FakeSocket(fail=True))

    manager.publish(BIZ_A, {"n": 1})
    await manager.drain()  # si el envío lanzara, esto lo propagaría

    assert manager.count(BIZ_A) == 0