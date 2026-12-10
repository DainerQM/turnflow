"""El día a día del personal: abrir el local, configurar, llamar y atender turnos."""

import uuid

import pytest
from sqlalchemy import select

from app.models import TicketEvent
from tests.api_helpers import API, PASSWORD, bearer, call_next, register, setup_shop, take_ticket

OP = f"{API}/operator"
ACTIONS = ["start", "complete", "no-show", "requeue", "cancel"]


async def _queue(client, shop):
    response = await client.get(f"{OP}/queue", headers=shop.headers)
    assert response.status_code == 200, response.text
    return response.json()


async def _act(client, shop, ticket_id, action):
    return await client.post(f"{OP}/tickets/{ticket_id}/{action}", headers=shop.headers)


async def _called_ticket(client, shop, name="Ana"):
    """Un cliente toma turno y el personal lo llama. Devuelve (turno del cliente, respuesta)."""
    ticket = await take_ticket(client, shop, name)
    called = await call_next(client, shop)
    assert called.status_code == 200, called.text
    return ticket, called.json()


async def _snapshot(client, ticket):
    return (await client.get(f"{API}/public/tickets/{ticket['public_id']}")).json()


async def _stations(client, shop):
    return (await client.get(f"{OP}/stations", headers=shop.headers)).json()


# ---------- el local ----------


async def test_a_new_business_starts_closed_with_a_clean_version(client):
    owner = await register(client)

    state = (await client.get(f"{OP}/business", headers=owner.headers)).json()

    assert state["code"] == owner.business_code
    assert state["is_open"] is False
    assert state["accepts_tickets"] is True
    assert state["queue_version"] == 0


async def test_opening_pausing_and_closing_each_bump_the_version(client):
    owner = await register(client)
    versions = []
    for action in ("open", "pause-intake", "resume-intake", "close"):
        response = await client.post(f"{OP}/business/{action}", headers=owner.headers)
        assert response.status_code == 200
        versions.append(response.json()["queue_version"])
    assert versions == [1, 2, 3, 4]


async def test_open_and_close_change_what_customers_can_do(client):
    owner = await setup_shop(client, open_=False)
    shop_url = f"{API}/public/businesses/{owner.business_code}"
    payload = {"service_id": owner.service_id, "client_name": "Ana", "client_token": "a" * 20}

    closed = await client.post(f"{shop_url}/tickets", json=payload)
    assert closed.status_code == 409
    assert closed.json()["error"]["code"] == "business_closed"

    await client.post(f"{OP}/business/open", headers=owner.headers)
    assert (await client.get(shop_url)).json()["is_open"] is True
    assert (await client.post(f"{shop_url}/tickets", json=payload)).status_code == 201


async def test_pausing_intake_stops_new_tickets_but_keeps_the_business_open(client):
    owner = await setup_shop(client)
    shop_url = f"{API}/public/businesses/{owner.business_code}"
    payload = {"service_id": owner.service_id, "client_name": "Ana", "client_token": "a" * 20}

    paused = (await client.post(f"{OP}/business/pause-intake", headers=owner.headers)).json()
    assert paused["is_open"] is True
    assert paused["accepts_tickets"] is False
    blocked = await client.post(f"{shop_url}/tickets", json=payload)
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "business_closed"

    await client.post(f"{OP}/business/resume-intake", headers=owner.headers)
    assert (await client.post(f"{shop_url}/tickets", json=payload)).status_code == 201


async def test_pausing_intake_does_not_affect_tickets_already_waiting(client):
    owner = await setup_shop(client)
    await take_ticket(client, owner)
    await client.post(f"{OP}/business/pause-intake", headers=owner.headers)

    called = await call_next(client, owner)

    assert called.status_code == 200
    assert called.json()["display_code"] == "A-001"


# ---------- servicios ----------


async def test_create_and_list_services(client):
    owner = await register(client)

    created = await client.post(
        f"{OP}/services",
        json={"name": "  Barba  ", "prefix": "B", "avg_duration_min": 30},
        headers=owner.headers,
    )

    assert created.status_code == 201
    body = created.json()
    assert body["name"] == "Barba"  # se recortan los espacios
    assert (body["prefix"], body["avg_duration_min"], body["is_active"]) == ("B", 30, True)
    listed = (await client.get(f"{OP}/services", headers=owner.headers)).json()
    assert [s["id"] for s in listed] == [body["id"]]


async def test_service_duration_defaults_to_fifteen_minutes(client):
    owner = await register(client)
    created = await client.post(
        f"{OP}/services", json={"name": "Consulta", "prefix": "C"}, headers=owner.headers
    )
    assert created.json()["avg_duration_min"] == 15


async def test_services_are_listed_by_prefix(client):
    owner = await register(client)
    for name, prefix in (("Barba", "B"), ("Corte", "A"), ("Tinte", "C")):
        response = await client.post(
            f"{OP}/services", json={"name": name, "prefix": prefix}, headers=owner.headers
        )
        assert response.status_code == 201
    listed = (await client.get(f"{OP}/services", headers=owner.headers)).json()
    assert [s["prefix"] for s in listed] == ["A", "B", "C"]


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"prefix": "a"}, "prefix"),
        ({"prefix": "ABCD"}, "prefix"),
        ({"prefix": "A1"}, "prefix"),
        ({"prefix": ""}, "prefix"),
        ({"avg_duration_min": 0}, "avg_duration_min"),
        ({"avg_duration_min": 481}, "avg_duration_min"),
        ({"name": "   "}, "name"),
    ],
)
async def test_service_input_is_validated(client, overrides, field):
    owner = await register(client)
    payload = {"name": "Corte", "prefix": "A", "avg_duration_min": 20}
    payload.update(overrides)

    response = await client.post(f"{OP}/services", json=payload, headers=owner.headers)

    assert response.status_code == 422
    fields = [e["field"][-1] for e in response.json()["error"]["details"]["errors"]]
    assert field in fields


async def test_a_prefix_cannot_be_used_twice_in_the_same_business(client):
    owner = await register(client)
    first = await client.post(
        f"{OP}/services", json={"name": "Corte", "prefix": "A"}, headers=owner.headers
    )
    second = await client.post(
        f"{OP}/services", json={"name": "Otro", "prefix": "A"}, headers=owner.headers
    )

    assert first.status_code == 201
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "prefix_in_use"
    assert len((await client.get(f"{OP}/services", headers=owner.headers)).json()) == 1


# ---------- puestos ----------


async def test_create_and_list_stations(client):
    owner = await register(client)

    created = await client.post(
        f"{OP}/stations", json={"name": "  Silla 1 "}, headers=owner.headers
    )

    assert created.status_code == 201
    body = created.json()
    assert body["name"] == "Silla 1"
    assert body["status"] == "available"
    assert body["current_ticket"] is None
    assert [s["name"] for s in await _stations(client, owner)] == ["Silla 1"]


async def test_station_names_are_unique_per_business(client):
    owner = await register(client)
    await client.post(f"{OP}/stations", json={"name": "Silla 1"}, headers=owner.headers)

    again = await client.post(f"{OP}/stations", json={"name": "Silla 1"}, headers=owner.headers)

    assert again.status_code == 409
    assert again.json()["error"]["code"] == "station_name_in_use"


@pytest.mark.parametrize("name", ["", "   ", "x" * 61])
async def test_station_name_is_validated(client, name):
    owner = await register(client)
    response = await client.post(f"{OP}/stations", json={"name": name}, headers=owner.headers)
    assert response.status_code == 422
    fields = [e["field"][-1] for e in response.json()["error"]["details"]["errors"]]
    assert "name" in fields


async def test_pause_and_resume_a_station(client):
    owner = await setup_shop(client)
    url = f"{OP}/stations/{owner.station_id}"

    paused = await client.post(f"{url}/pause", headers=owner.headers)
    assert paused.status_code == 200
    assert paused.json()["status"] == "paused"
    assert (await client.post(f"{url}/pause", headers=owner.headers)).json()["status"] == "paused"

    resumed = await client.post(f"{url}/resume", headers=owner.headers)
    assert resumed.json()["status"] == "available"
    assert (await client.post(f"{url}/resume", headers=owner.headers)).json()["status"] == "available"


async def test_a_paused_station_cannot_call_tickets(client):
    owner = await setup_shop(client)
    await take_ticket(client, owner)
    url = f"{OP}/stations/{owner.station_id}"
    await client.post(f"{url}/pause", headers=owner.headers)

    blocked = await call_next(client, owner)

    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "station_unavailable"
    await client.post(f"{url}/resume", headers=owner.headers)
    assert (await call_next(client, owner)).status_code == 200


async def test_a_busy_station_cannot_be_paused_until_it_is_free(client):
    owner = await setup_shop(client)
    _, called = await _called_ticket(client, owner)
    url = f"{OP}/stations/{owner.station_id}/pause"

    busy = await client.post(url, headers=owner.headers)
    assert busy.status_code == 409
    assert busy.json()["error"]["code"] == "station_busy"

    await _act(client, owner, called["ticket_id"], "start")
    await _act(client, owner, called["ticket_id"], "complete")
    assert (await client.post(url, headers=owner.headers)).status_code == 200


async def test_a_busy_station_cannot_call_a_second_ticket(client):
    owner = await setup_shop(client)
    await take_ticket(client, owner, "Ana")
    await take_ticket(client, owner, "Beto")
    assert (await call_next(client, owner)).status_code == 200

    second = await call_next(client, owner)

    assert second.status_code == 409
    assert second.json()["error"]["code"] == "station_unavailable"


@pytest.mark.parametrize("action", ["pause", "resume", "call-next"])
async def test_unknown_station_is_404(client, action):
    owner = await register(client)
    response = await client.post(f"{OP}/stations/{uuid.uuid4()}/{action}", headers=owner.headers)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "station_not_found"


async def test_a_malformed_station_id_is_a_validation_error(client):
    owner = await register(client)
    response = await client.post(f"{OP}/stations/no-es-un-uuid/pause", headers=owner.headers)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


# ---------- la fila ----------


async def test_an_empty_queue(client):
    owner = await setup_shop(client)

    queue = await _queue(client, owner)

    assert queue["waiting"] == []
    assert queue["in_progress"] == []
    assert [(s["name"], s["status"], s["current_ticket"]) for s in queue["stations"]] == [
        ("Silla 1", "available", None)
    ]
    assert queue["business"]["is_open"] is True
    assert queue["version"] == queue["business"]["queue_version"]


async def test_the_queue_lists_names_in_arrival_order(client):
    owner = await setup_shop(client)
    await take_ticket(client, owner, "Ana")
    await take_ticket(client, owner, "Beto")

    queue = await _queue(client, owner)

    assert [(t["display_code"], t["client_name"]) for t in queue["waiting"]] == [
        ("A-001", "Ana"),
        ("A-002", "Beto"),
    ]


async def test_the_queue_follows_a_ticket_through_the_service(client):
    owner = await setup_shop(client)
    await take_ticket(client, owner, "Ana")
    await take_ticket(client, owner, "Beto")

    called = (await call_next(client, owner)).json()
    queue = await _queue(client, owner)
    assert [t["client_name"] for t in queue["waiting"]] == ["Beto"]
    assert [
        (t["client_name"], t["status"], t["station"]["name"]) for t in queue["in_progress"]
    ] == [("Ana", "called", "Silla 1")]
    assert [(s["status"], s["current_ticket"]) for s in queue["stations"]] == [("busy", "A-001")]

    await _act(client, owner, called["ticket_id"], "start")
    queue = await _queue(client, owner)
    assert [t["status"] for t in queue["in_progress"]] == ["in_service"]

    await _act(client, owner, called["ticket_id"], "complete")
    queue = await _queue(client, owner)
    assert queue["in_progress"] == []
    assert [(s["status"], s["current_ticket"]) for s in queue["stations"]] == [("available", None)]


# ---------- llamar y atender ----------


async def test_call_next_with_nobody_waiting_returns_204(client):
    owner = await setup_shop(client)

    response = await call_next(client, owner)

    assert response.status_code == 204
    assert response.content == b""


async def test_a_ticket_goes_from_waiting_to_completed(client):
    owner = await setup_shop(client)
    ticket = await take_ticket(client, owner, "Ana")

    called = await call_next(client, owner)
    body = called.json()
    assert called.status_code == 200
    assert body["status"] == "called"
    assert body["display_code"] == "A-001"
    assert body["station_id"] == owner.station_id
    snapshot = await _snapshot(client, ticket)
    assert snapshot["status"] == "called"
    assert snapshot["station"]["name"] == "Silla 1"
    assert snapshot["current_number"] == "A-001"

    started = await _act(client, owner, body["ticket_id"], "start")
    assert started.json()["status"] == "in_service"
    done = await _act(client, owner, body["ticket_id"], "complete")
    assert done.json()["status"] == "completed"

    assert (await _snapshot(client, ticket))["status"] == "completed"
    assert [s["status"] for s in await _stations(client, owner)] == ["available"]


async def test_tickets_are_served_in_arrival_order(client):
    owner = await setup_shop(client)
    for name in ("Ana", "Beto", "Carla"):
        await take_ticket(client, owner, name)

    served = []
    for _ in range(3):
        called = (await call_next(client, owner)).json()
        served.append(called["display_code"])
        await _act(client, owner, called["ticket_id"], "start")
        await _act(client, owner, called["ticket_id"], "complete")

    assert served == ["A-001", "A-002", "A-003"]
    assert (await call_next(client, owner)).status_code == 204


async def test_a_no_show_frees_the_station(client):
    owner = await setup_shop(client)
    ticket, called = await _called_ticket(client, owner)

    response = await _act(client, owner, called["ticket_id"], "no-show")

    assert response.status_code == 200
    assert response.json()["status"] == "no_show"
    assert (await _snapshot(client, ticket))["status"] == "no_show"
    assert [s["status"] for s in await _stations(client, owner)] == ["available"]


async def test_requeue_sends_the_ticket_behind_the_others(client):
    owner = await setup_shop(client)
    await take_ticket(client, owner, "Ana")
    await take_ticket(client, owner, "Beto")
    first = (await call_next(client, owner)).json()

    requeued = await _act(client, owner, first["ticket_id"], "requeue")

    assert requeued.status_code == 200
    assert requeued.json()["status"] == "waiting"
    assert requeued.json()["station_id"] is None
    assert (await call_next(client, owner)).json()["display_code"] == "A-002"


async def test_a_ticket_can_only_be_requeued_once(client):
    owner = await setup_shop(client)
    _, called = await _called_ticket(client, owner)
    assert (await _act(client, owner, called["ticket_id"], "requeue")).status_code == 200

    again = await call_next(client, owner)
    assert again.json()["ticket_id"] == called["ticket_id"]  # era el único en espera

    second = await _act(client, owner, called["ticket_id"], "requeue")
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "requeue_limit_exceeded"


async def test_staff_can_cancel_a_waiting_ticket(client):
    owner = await setup_shop(client)
    await take_ticket(client, owner)
    ticket_id = (await _queue(client, owner))["waiting"][0]["id"]

    response = await _act(client, owner, ticket_id, "cancel")

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"
    assert (await _queue(client, owner))["waiting"] == []


@pytest.mark.parametrize("until", ["called", "in_service"])
async def test_cancelling_a_ticket_in_progress_frees_the_station(client, until):
    owner = await setup_shop(client)
    _, called = await _called_ticket(client, owner)
    if until == "in_service":
        await _act(client, owner, called["ticket_id"], "start")

    response = await _act(client, owner, called["ticket_id"], "cancel")

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"
    assert [s["status"] for s in await _stations(client, owner)] == ["available"]


# ---------- lo que no se puede hacer ----------


async def test_cannot_complete_a_ticket_that_was_never_started(client):
    owner = await setup_shop(client)
    _, called = await _called_ticket(client, owner)

    response = await _act(client, owner, called["ticket_id"], "complete")

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "invalid_transition"
    assert error["details"] == {"from": "called", "to": "completed"}


async def test_cannot_start_a_ticket_that_is_still_waiting(client):
    owner = await setup_shop(client)
    await take_ticket(client, owner)
    ticket_id = (await _queue(client, owner))["waiting"][0]["id"]

    response = await _act(client, owner, ticket_id, "start")

    assert response.status_code == 409
    assert response.json()["error"]["details"] == {"from": "waiting", "to": "in_service"}


@pytest.mark.parametrize("action", ACTIONS)
async def test_finished_tickets_accept_no_more_actions(client, action):
    owner = await setup_shop(client)
    _, called = await _called_ticket(client, owner)
    await _act(client, owner, called["ticket_id"], "start")
    await _act(client, owner, called["ticket_id"], "complete")

    response = await _act(client, owner, called["ticket_id"], action)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "invalid_transition"


@pytest.mark.parametrize("action", ACTIONS)
async def test_unknown_ticket_is_404(client, action):
    owner = await register(client)
    response = await client.post(f"{OP}/tickets/{uuid.uuid4()}/{action}", headers=owner.headers)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "ticket_not_found"


async def test_a_malformed_ticket_id_is_a_validation_error(client):
    owner = await register(client)
    response = await client.post(f"{OP}/tickets/no-es-un-uuid/start", headers=owner.headers)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


# ---------- versiones y auditoría ----------


async def test_every_action_returns_the_next_versions(client):
    owner = await setup_shop(client)
    await take_ticket(client, owner)

    called = (await call_next(client, owner)).json()
    started = (await _act(client, owner, called["ticket_id"], "start")).json()
    done = (await _act(client, owner, called["ticket_id"], "complete")).json()

    base = called["queue_version"]
    assert [started["queue_version"], done["queue_version"]] == [base + 1, base + 2]
    assert [called["ticket_version"], started["ticket_version"], done["ticket_version"]] == [2, 3, 4]


async def test_events_record_who_did_what(client, maker):
    owner = await setup_shop(client)
    await take_ticket(client, owner)
    called = (await call_next(client, owner)).json()
    await _act(client, owner, called["ticket_id"], "start")
    await _act(client, owner, called["ticket_id"], "complete")

    async with maker() as s:
        stmt = (
            select(
                TicketEvent.from_status,
                TicketEvent.to_status,
                TicketEvent.actor_type,
                TicketEvent.actor_id,
            )
            .where(TicketEvent.ticket_id == uuid.UUID(called["ticket_id"]))
            .order_by(TicketEvent.id)
        )
        rows = (await s.execute(stmt)).all()

    assert [(r.from_status, r.to_status, r.actor_type) for r in rows] == [
        (None, "waiting", "client"),
        ("waiting", "called", "operator"),
        ("called", "in_service", "operator"),
        ("in_service", "completed", "operator"),
    ]
    assert rows[0].actor_id is None  # el cliente no tiene cuenta
    assert {r.actor_id for r in rows[1:]} == {uuid.UUID(owner.user_id)}


# ---------- el equipo ----------


async def test_the_owner_creates_and_lists_staff(client):
    owner = await register(client)

    created = await client.post(
        f"{OP}/users",
        json={"email": "Operador@Example.com", "password": PASSWORD},
        headers=owner.headers,
    )

    assert created.status_code == 201
    body = created.json()
    assert (body["email"], body["role"], body["is_active"]) == (
        "operador@example.com",
        "operator",
        True,
    )
    listed = (await client.get(f"{OP}/users", headers=owner.headers)).json()
    assert sorted((u["email"], u["role"]) for u in listed) == sorted(
        [(owner.email, "owner"), ("operador@example.com", "operator")]
    )


async def test_staff_email_must_be_unique_across_the_whole_system(client):
    a = await register(client)
    b = await register(client)

    taken = await client.post(
        f"{OP}/users", json={"email": a.email, "password": PASSWORD}, headers=b.headers
    )
    shouting = await client.post(
        f"{OP}/users", json={"email": a.email.upper(), "password": PASSWORD}, headers=b.headers
    )

    assert taken.status_code == 409
    assert taken.json()["error"]["code"] == "email_in_use"
    assert shouting.status_code == 409


async def test_staff_password_must_be_long_enough(client):
    owner = await register(client)
    response = await client.post(
        f"{OP}/users", json={"email": "nuevo@example.com", "password": "corta"}, headers=owner.headers
    )
    assert response.status_code == 422


async def test_a_new_staff_member_logs_in_to_the_same_business(client):
    owner = await setup_shop(client)
    await client.post(
        f"{OP}/users",
        json={"email": "operador@example.com", "password": PASSWORD},
        headers=owner.headers,
    )

    login = await client.post(
        f"{API}/auth/login", json={"email": "operador@example.com", "password": PASSWORD}
    )
    me = await client.get(
        f"{API}/auth/me", headers=bearer(login.json()["access_token"])
    )

    assert login.status_code == 200
    assert me.json()["user"]["role"] == "operator"
    assert me.json()["business"]["code"] == owner.business_code