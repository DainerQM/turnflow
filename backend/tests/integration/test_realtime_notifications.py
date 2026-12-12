"""Los avisos llegan a quien corresponde, con la versión correcta, y a nadie más."""

import json
import uuid

import pytest
from sqlalchemy import select

from app.models import Business
from app.realtime.connection_manager import manager
from tests.api_helpers import API, call_next, setup_shop, take_ticket

OP = f"{API}/operator"
ALLOWED_KEYS = {"type", "business_id", "version", "reason", "timestamp"}


class FakeSocket:
    """Un WebSocket de mentira: guarda lo que le envían y puede fallar."""

    def __init__(self, *, fail: bool = False):
        self.fail = fail
        self.sent: list[dict] = []

    async def send_json(self, data):
        if self.fail:
            raise RuntimeError("conexión caída")
        self.sent.append(data)

    async def close(self, code: int = 1000):
        pass


@pytest.fixture(autouse=True)
def _clean_manager():
    manager.reset()
    yield
    manager.reset()


async def _business_id(maker, shop):
    async with maker() as s:
        stmt = select(Business.id).where(Business.code == shop.business_code)
        return (await s.execute(stmt)).scalar_one()


async def _listen(maker, shop, *, fail: bool = False) -> FakeSocket:
    socket = FakeSocket(fail=fail)
    manager.add(await _business_id(maker, shop), socket)
    return socket


async def _post(client, url, shop):
    response = await client.post(url, headers=shop.headers)
    await manager.drain()
    return response


async def test_taking_a_ticket_notifies_the_business(client, maker):
    owner = await setup_shop(client)
    listener = await _listen(maker, owner)

    await take_ticket(client, owner)
    await manager.drain()

    assert len(listener.sent) == 1
    message = listener.sent[0]
    assert message["type"] == "queue.updated"
    assert message["reason"] == "ticket.created"
    assert message["business_id"] == str(await _business_id(maker, owner))
    current = (await client.get(f"{OP}/business", headers=owner.headers)).json()["queue_version"]
    assert message["version"] == current


async def test_only_the_affected_business_is_notified(client, maker):
    a = await setup_shop(client, business_name="Local A")
    b = await setup_shop(client, business_name="Local B")
    listener_a = await _listen(maker, a)
    listener_b = await _listen(maker, b)

    await take_ticket(client, a)
    await manager.drain()

    assert [m["reason"] for m in listener_a.sent] == ["ticket.created"]
    assert listener_b.sent == []


async def test_every_listener_of_the_business_gets_the_notice(client, maker):
    owner = await setup_shop(client)
    first = await _listen(maker, owner)
    second = await _listen(maker, owner)

    await take_ticket(client, owner)
    await manager.drain()

    assert len(first.sent) == len(second.sent) == 1
    assert first.sent == second.sent


async def test_a_full_service_cycle_sends_one_notice_per_step(client, maker):
    owner = await setup_shop(client)
    listener = await _listen(maker, owner)

    await take_ticket(client, owner)
    await manager.drain()
    called = (await call_next(client, owner)).json()
    await manager.drain()
    for action in ("start", "complete"):
        response = await _post(client, f"{OP}/tickets/{called['ticket_id']}/{action}", owner)
        assert response.status_code == 200

    assert [m["reason"] for m in listener.sent] == [
        "ticket.created",
        "ticket.called",
        "ticket.started",
        "ticket.completed",
    ]
    versions = [m["version"] for m in listener.sent]
    assert versions == sorted(versions)
    assert len(set(versions)) == 4  # cada aviso trae una versión nueva


@pytest.mark.parametrize(
    ("action", "reason"),
    [
        ("no-show", "ticket.no_show"),
        ("requeue", "ticket.requeued"),
        ("cancel", "ticket.cancelled"),
    ],
)
async def test_operator_actions_report_their_reason(client, maker, action, reason):
    owner = await setup_shop(client)
    await take_ticket(client, owner)
    called = (await call_next(client, owner)).json()
    listener = await _listen(maker, owner)

    response = await _post(client, f"{OP}/tickets/{called['ticket_id']}/{action}", owner)

    assert response.status_code == 200
    assert [m["reason"] for m in listener.sent] == [reason]


@pytest.mark.parametrize(
    ("action", "reason"),
    [
        ("open", "business.opened"),
        ("close", "business.closed"),
        ("pause-intake", "business.intake_paused"),
        ("resume-intake", "business.intake_resumed"),
    ],
)
async def test_business_state_changes_report_their_reason(client, maker, action, reason):
    owner = await setup_shop(client, open_=False)
    listener = await _listen(maker, owner)

    response = await _post(client, f"{OP}/business/{action}", owner)

    assert response.status_code == 200
    assert [m["reason"] for m in listener.sent] == [reason]
    assert listener.sent[0]["version"] == response.json()["queue_version"]


async def test_pausing_and_resuming_a_station_notifies(client, maker):
    owner = await setup_shop(client)
    listener = await _listen(maker, owner)
    url = f"{OP}/stations/{owner.station_id}"

    assert (await _post(client, f"{url}/pause", owner)).status_code == 200
    assert (await _post(client, f"{url}/resume", owner)).status_code == 200

    assert [m["reason"] for m in listener.sent] == ["station.paused", "station.resumed"]


async def test_a_client_cancelling_notifies_the_business(client, maker):
    owner = await setup_shop(client)
    ticket = await take_ticket(client, owner)
    listener = await _listen(maker, owner)

    response = await client.post(
        f"{API}/public/tickets/{ticket['public_id']}/cancel",
        json={"client_token": ticket["client_token"]},
    )
    await manager.drain()

    assert response.status_code == 200
    assert [m["reason"] for m in listener.sent] == ["ticket.cancelled"]


async def test_call_next_with_nobody_waiting_sends_nothing(client, maker):
    owner = await setup_shop(client)
    listener = await _listen(maker, owner)

    response = await call_next(client, owner)
    await manager.drain()

    assert response.status_code == 204
    assert listener.sent == []


async def test_rejected_actions_send_nothing(client, maker):
    owner = await setup_shop(client)
    await take_ticket(client, owner)
    called = (await call_next(client, owner)).json()
    listener = await _listen(maker, owner)

    invalid = await _post(client, f"{OP}/tickets/{called['ticket_id']}/complete", owner)
    missing = await _post(client, f"{OP}/tickets/{uuid.uuid4()}/start", owner)

    assert invalid.status_code == 409
    assert missing.status_code == 404
    assert listener.sent == []


async def test_actions_on_another_business_notify_nobody(client, maker):
    a = await setup_shop(client, business_name="Local A")
    b = await setup_shop(client, business_name="Local B")
    await take_ticket(client, a)
    called = (await call_next(client, a)).json()
    listener_a = await _listen(maker, a)
    listener_b = await _listen(maker, b)

    response = await _post(client, f"{OP}/tickets/{called['ticket_id']}/complete", b)

    assert response.status_code == 404
    assert listener_a.sent == []
    assert listener_b.sent == []


async def test_notices_carry_no_personal_data(client, maker):
    owner = await setup_shop(client)
    listener = await _listen(maker, owner)

    await take_ticket(client, owner, "Nombre-Secreto", token="token-secreto-123456789")
    await manager.drain()
    await call_next(client, owner)
    await manager.drain()

    assert len(listener.sent) == 2
    text = json.dumps(listener.sent)
    assert "Nombre-Secreto" not in text
    assert "token-secreto" not in text
    assert all(set(message) == ALLOWED_KEYS for message in listener.sent)


async def test_a_dead_listener_does_not_break_the_request(client, maker):
    owner = await setup_shop(client)
    await _listen(maker, owner, fail=True)

    await take_ticket(client, owner)  # el propio helper exige un 201
    await manager.drain()

    assert manager.count(await _business_id(maker, owner)) == 0  # se le sacó de la sala