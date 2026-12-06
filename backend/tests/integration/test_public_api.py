import uuid

import pytest

from app.core.clock import local_today
from app.services import ticket_service
from tests.factories import make_business, make_service, make_station

BASE = "/api/v1/public"
TOKEN_A = "a" * 20
TOKEN_B = "b" * 20
TOKEN_C = "c" * 20


async def _take(client, shop, name="Ana", token=TOKEN_A, service_id=None):
    return await client.post(
        f"{BASE}/businesses/{shop.code}/tickets",
        json={
            "service_id": str(service_id or shop.service_id),
            "client_name": name,
            "client_token": token,
        },
    )


async def _call_next(maker, shop):
    async with maker() as s:
        called = await ticket_service.call_next(
            s,
            business_id=shop.business_id,
            station_id=shop.station_id,
            service_date=local_today("America/Bogota"),
        )
        await s.commit()
        return called


# ---------- el local ----------


async def test_business_info_lists_services_and_queue_size(client, shop):
    response = await client.get(f"{BASE}/businesses/{shop.code}")

    assert response.status_code == 200
    body = response.json()
    assert body["code"] == shop.code
    assert body["is_open"] is True
    assert body["waiting_count"] == 0
    assert [(s["name"], s["prefix"], s["avg_duration_min"]) for s in body["services"]] == [
        ("Corte", "A", 20)
    ]

    await _take(client, shop)
    assert (await client.get(f"{BASE}/businesses/{shop.code}")).json()["waiting_count"] == 1


async def test_business_code_is_case_insensitive(client, shop):
    assert (await client.get(f"{BASE}/businesses/{shop.code.lower()}")).status_code == 200


async def test_unknown_business_is_404_with_uniform_error(client):
    response = await client.get(f"{BASE}/businesses/NOEXISTE")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "business_not_found"


async def test_inactive_services_are_not_listed(client, shop, maker):
    async with maker() as s:
        from sqlalchemy import update

        from app.models import Service

        await s.execute(update(Service).where(Service.id == shop.service_id).values(is_active=False))
        await s.commit()
    assert (await client.get(f"{BASE}/businesses/{shop.code}")).json()["services"] == []


# ---------- tomar turno ----------


async def test_taking_a_ticket_returns_the_live_snapshot(client, shop):
    response = await _take(client, shop)

    assert response.status_code == 201
    body = response.json()
    assert body["display_code"] == "A-001"
    assert body["status"] == "waiting"
    assert body["ahead"] == 0
    assert body["estimated_wait_min"] == 0
    assert body["current_number"] is None
    assert body["station"] is None
    assert body["service"]["name"] == "Corte"
    assert len(body["public_id"]) == 22
    assert body["version"] == 1


async def test_snapshot_matches_what_taking_the_ticket_returned(client, shop):
    taken = (await _take(client, shop)).json()
    fetched = await client.get(f"{BASE}/tickets/{taken['public_id']}")
    assert fetched.status_code == 200
    assert fetched.json() == taken
    assert fetched.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(("extra_stations", "expected_wait"), [(0, 20), (1, 10)])
async def test_people_ahead_and_estimated_wait(client, shop, maker, extra_stations, expected_wait):
    async with maker() as s:
        for i in range(extra_stations):
            await make_station(s, await _business(s, shop), name=f"Extra {i}")
        await s.commit()

    first = (await _take(client, shop, "Ana", TOKEN_A)).json()
    second = (await _take(client, shop, "Beto", TOKEN_B)).json()

    assert first["ahead"] == 0
    assert second["ahead"] == 1
    assert second["estimated_wait_min"] == expected_wait
    assert second["display_code"] == "A-002"


async def _business(session, shop):
    from app.models import Business

    return await session.get(Business, shop.business_id)


async def test_same_device_cannot_take_two_active_tickets(client, shop):
    assert (await _take(client, shop)).status_code == 201
    response = await _take(client, shop, "Ana otra vez")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "already_has_active_ticket"


async def test_closed_business_does_not_accept_tickets(client, maker):
    async with maker() as s:
        closed = await make_business(s, is_open=False)
        service = await make_service(s, closed)
        await s.commit()
        code, service_id = closed.code, service.id
    response = await client.post(
        f"{BASE}/businesses/{code}/tickets",
        json={"service_id": str(service_id), "client_name": "Ana", "client_token": TOKEN_A},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "business_closed"


async def test_unknown_service_is_404(client, shop):
    response = await _take(client, shop, service_id=uuid.uuid4())
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "service_not_found"


@pytest.mark.parametrize(
    ("overrides", "bad_field"),
    [
        ({"client_token": "corto"}, "client_token"),
        ({"client_token": "x" * 16 + " con espacios"}, "client_token"),
        ({"client_name": "   "}, "client_name"),
        ({"client_name": "n" * 61}, "client_name"),
        ({"service_id": "no-es-un-uuid"}, "service_id"),
    ],
)
async def test_invalid_payloads_are_rejected(client, shop, overrides, bad_field):
    payload = {"service_id": str(shop.service_id), "client_name": "Ana", "client_token": TOKEN_A}
    payload.update(overrides)

    response = await client.post(f"{BASE}/businesses/{shop.code}/tickets", json=payload)

    assert response.status_code == 422
    fields = [e["field"][-1] for e in response.json()["error"]["details"]["errors"]]
    assert bad_field in fields


async def test_client_name_is_trimmed(client, shop, maker):
    await _take(client, shop, name="  Ana  ")
    async with maker() as s:
        from sqlalchemy import select

        from app.models import Ticket

        name = (await s.execute(select(Ticket.client_name))).scalar_one()
    assert name == "Ana"


# ---------- ver mi turno ----------


async def test_unknown_ticket_is_404(client):
    response = await client.get(f"{BASE}/tickets/{'x' * 22}")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "ticket_not_found"


async def test_snapshot_follows_the_ticket_when_it_is_called(client, shop, maker):
    first = (await _take(client, shop, "Ana", TOKEN_A)).json()
    second = (await _take(client, shop, "Beto", TOKEN_B)).json()

    await _call_next(maker, shop)

    mine = (await client.get(f"{BASE}/tickets/{first['public_id']}")).json()
    assert mine["status"] == "called"
    assert mine["station"]["name"] == "Silla 1"
    assert mine["current_number"] == "A-001"
    assert mine["estimated_wait_min"] is None  # ya no está esperando
    assert mine["version"] == 3  # 2 turnos creados + 1 llamado

    behind = (await client.get(f"{BASE}/tickets/{second['public_id']}")).json()
    assert behind["status"] == "waiting"
    assert behind["ahead"] == 0  # Ana ya salió de la fila
    assert behind["station"] is None
    assert behind["current_number"] == "A-001"  # lo que ve todo el que espera


async def test_a_client_never_sees_other_clients_names(client, shop, maker):
    await _take(client, shop, "Nombre-Secreto-De-Ana", TOKEN_A)
    second = (await _take(client, shop, "Beto", TOKEN_B)).json()
    await _call_next(maker, shop)

    response = await client.get(f"{BASE}/tickets/{second['public_id']}")

    assert "Nombre-Secreto-De-Ana" not in response.text
    assert "client_name" not in response.text
    assert "client_token" not in response.text


# ---------- cancelar ----------


async def test_client_cancels_with_their_token(client, shop):
    ticket = (await _take(client, shop)).json()

    response = await client.post(
        f"{BASE}/tickets/{ticket['public_id']}/cancel", json={"client_token": TOKEN_A}
    )

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"
    # y queda libre para sacar un turno nuevo
    assert (await _take(client, shop)).status_code == 201


async def test_cancel_with_someone_elses_token_is_forbidden(client, shop):
    ticket = (await _take(client, shop, "Ana", TOKEN_A)).json()

    response = await client.post(
        f"{BASE}/tickets/{ticket['public_id']}/cancel", json={"client_token": TOKEN_C}
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "invalid_client_token"
    assert (await client.get(f"{BASE}/tickets/{ticket['public_id']}")).json()["status"] == "waiting"


async def test_cancel_unknown_ticket_is_404(client):
    response = await client.post(
        f"{BASE}/tickets/{'x' * 22}/cancel", json={"client_token": TOKEN_A}
    )
    assert response.status_code == 404


async def test_client_cannot_cancel_after_being_called(client, shop, maker):
    ticket = (await _take(client, shop)).json()
    await _call_next(maker, shop)

    response = await client.post(
        f"{BASE}/tickets/{ticket['public_id']}/cancel", json={"client_token": TOKEN_A}
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "action_not_allowed"
    assert (await client.get(f"{BASE}/tickets/{ticket['public_id']}")).json()["status"] == "called"


async def test_cancelling_twice_is_a_conflict_not_a_crash(client, shop):
    ticket = (await _take(client, shop)).json()
    url = f"{BASE}/tickets/{ticket['public_id']}/cancel"
    assert (await client.post(url, json={"client_token": TOKEN_A})).status_code == 200

    again = await client.post(url, json={"client_token": TOKEN_A})

    assert again.status_code == 409
    assert again.json()["error"]["code"] == "invalid_transition"
