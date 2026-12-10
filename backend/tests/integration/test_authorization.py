"""Quién puede hacer qué, y que un negocio jamás toque los datos de otro."""

import uuid

import pytest
from sqlalchemy import update

from app.models import User
from tests.api_helpers import API, PASSWORD, bearer, call_next, setup_shop, take_ticket

OP = f"{API}/operator"
FAKE = uuid.uuid4()
STAFF_EMAIL = "operador@example.com"

PROTECTED = [
    ("GET", "/auth/me", None),
    ("GET", "/operator/business", None),
    ("POST", "/operator/business/open", None),
    ("POST", "/operator/business/close", None),
    ("POST", "/operator/business/pause-intake", None),
    ("POST", "/operator/business/resume-intake", None),
    ("GET", "/operator/users", None),
    ("POST", "/operator/users", {"email": "otro@example.com", "password": "una-clave-larga-123"}),
    ("GET", "/operator/services", None),
    ("POST", "/operator/services", {"name": "Corte", "prefix": "A"}),
    ("GET", "/operator/stations", None),
    ("POST", "/operator/stations", {"name": "Silla"}),
    ("POST", f"/operator/stations/{FAKE}/pause", None),
    ("POST", f"/operator/stations/{FAKE}/resume", None),
    ("GET", "/operator/queue", None),
    ("POST", f"/operator/stations/{FAKE}/call-next", None),
    ("POST", f"/operator/tickets/{FAKE}/start", None),
    ("POST", f"/operator/tickets/{FAKE}/complete", None),
    ("POST", f"/operator/tickets/{FAKE}/no-show", None),
    ("POST", f"/operator/tickets/{FAKE}/requeue", None),
    ("POST", f"/operator/tickets/{FAKE}/cancel", None),
]
PROTECTED_IDS = [f"{m} {p.replace(str(FAKE), '{id}')}" for m, p, _ in PROTECTED]

OWNER_ONLY = [
    ("POST", "/operator/services", {"name": "Barba", "prefix": "B"}),
    ("POST", "/operator/stations", {"name": "Silla 2"}),
    ("GET", "/operator/users", None),
    ("POST", "/operator/users", {"email": "otro@example.com", "password": PASSWORD}),
]
OWNER_ONLY_IDS = ["crear servicio", "crear puesto", "listar equipo", "crear persona del equipo"]


async def _staff_member(client, owner, email=STAFF_EMAIL):
    """El dueño da de alta a una persona del equipo; devuelve sus cabeceras de acceso."""
    created = await client.post(
        f"{OP}/users", json={"email": email, "password": PASSWORD}, headers=owner.headers
    )
    assert created.status_code == 201, created.text
    login = await client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD})
    assert login.status_code == 200, login.text
    return bearer(login.json()["access_token"])


async def _two_shops(client):
    a = await setup_shop(client, business_name="Local A")
    b = await setup_shop(client, business_name="Local B")
    return a, b


# ---------- sin sesión no se entra a ninguna parte ----------


@pytest.mark.parametrize(("method", "path", "body"), PROTECTED, ids=PROTECTED_IDS)
async def test_every_protected_endpoint_rejects_requests_without_a_token(
    client, method, path, body
):
    response = await client.request(method, f"{API}{path}", json=body)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"


@pytest.mark.parametrize(("method", "path", "body"), PROTECTED, ids=PROTECTED_IDS)
async def test_every_protected_endpoint_rejects_a_garbage_token(client, method, path, body):
    response = await client.request(method, f"{API}{path}", json=body, headers=bearer("basura"))
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_token"


# ---------- el equipo (rol operator) ----------


@pytest.mark.parametrize(("method", "path", "body"), OWNER_ONLY, ids=OWNER_ONLY_IDS)
async def test_staff_cannot_use_owner_only_endpoints(client, method, path, body):
    owner = await setup_shop(client)
    staff = await _staff_member(client, owner)

    response = await client.request(method, f"{API}{path}", json=body, headers=staff)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"


async def test_forbidden_attempts_by_staff_leave_nothing_behind(client):
    owner = await setup_shop(client)
    staff = await _staff_member(client, owner)

    await client.post(f"{OP}/services", json={"name": "Barba", "prefix": "B"}, headers=staff)
    await client.post(f"{OP}/stations", json={"name": "Silla 2"}, headers=staff)

    services = (await client.get(f"{OP}/services", headers=owner.headers)).json()
    stations = (await client.get(f"{OP}/stations", headers=owner.headers)).json()
    assert [s["prefix"] for s in services] == ["A"]
    assert [s["name"] for s in stations] == ["Silla 1"]


async def test_staff_can_run_the_queue(client):
    owner = await setup_shop(client)
    staff = await _staff_member(client, owner)
    await take_ticket(client, owner)

    called = await client.post(f"{OP}/stations/{owner.station_id}/call-next", headers=staff)
    assert called.status_code == 200
    ticket_id = called.json()["ticket_id"]
    for action, expected in (("start", "in_service"), ("complete", "completed")):
        response = await client.post(f"{OP}/tickets/{ticket_id}/{action}", headers=staff)
        assert response.status_code == 200
        assert response.json()["status"] == expected

    for path in ("/business", "/queue", "/services", "/stations"):
        assert (await client.get(f"{OP}{path}", headers=staff)).status_code == 200


async def test_staff_can_open_and_close_the_business(client):
    owner = await setup_shop(client, open_=False)
    staff = await _staff_member(client, owner)

    opened = await client.post(f"{OP}/business/open", headers=staff)
    assert opened.status_code == 200
    assert opened.json()["is_open"] is True
    closed = await client.post(f"{OP}/business/close", headers=staff)
    assert closed.json()["is_open"] is False


async def test_a_deactivated_staff_member_is_locked_out_immediately(client, maker):
    owner = await setup_shop(client)
    staff = await _staff_member(client, owner)
    assert (await client.get(f"{OP}/queue", headers=staff)).status_code == 200

    async with maker() as s:
        await s.execute(update(User).where(User.email == STAFF_EMAIL).values(is_active=False))
        await s.commit()

    assert (await client.get(f"{OP}/queue", headers=staff)).status_code == 401
    assert (await client.get(f"{OP}/queue", headers=owner.headers)).status_code == 200


# ---------- un negocio no puede tocar a otro ----------


@pytest.mark.parametrize("action", ["start", "complete", "no-show", "requeue", "cancel"])
async def test_staff_of_another_business_cannot_touch_a_ticket(client, action):
    a, b = await _two_shops(client)
    await take_ticket(client, a)
    called = (await call_next(client, a)).json()

    response = await client.post(
        f"{OP}/tickets/{called['ticket_id']}/{action}", headers=b.headers
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "ticket_not_found"
    queue = (await client.get(f"{OP}/queue", headers=a.headers)).json()
    assert [t["status"] for t in queue["in_progress"]] == ["called"]


async def test_staff_of_another_business_cannot_cancel_a_waiting_ticket(client):
    a, b = await _two_shops(client)
    await take_ticket(client, a)
    ticket_id = (await client.get(f"{OP}/queue", headers=a.headers)).json()["waiting"][0]["id"]

    response = await client.post(f"{OP}/tickets/{ticket_id}/cancel", headers=b.headers)

    assert response.status_code == 404
    assert len((await client.get(f"{OP}/queue", headers=a.headers)).json()["waiting"]) == 1


@pytest.mark.parametrize("action", ["call-next", "pause", "resume"])
async def test_staff_of_another_business_cannot_use_a_station(client, action):
    a, b = await _two_shops(client)
    await take_ticket(client, a)

    response = await client.post(f"{OP}/stations/{a.station_id}/{action}", headers=b.headers)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "station_not_found"
    stations = (await client.get(f"{OP}/stations", headers=a.headers)).json()
    assert [s["status"] for s in stations] == ["available"]
    assert len((await client.get(f"{OP}/queue", headers=a.headers)).json()["waiting"]) == 1


async def test_each_business_only_sees_its_own_queue_and_stations(client):
    a, b = await _two_shops(client)
    await take_ticket(client, a, "Ana")
    await take_ticket(client, a, "Beto")

    queue_a = (await client.get(f"{OP}/queue", headers=a.headers)).json()
    queue_b = (await client.get(f"{OP}/queue", headers=b.headers)).json()

    assert len(queue_a["waiting"]) == 2
    assert queue_b["waiting"] == []
    assert {s["id"] for s in queue_a["stations"]} == {a.station_id}
    assert {s["id"] for s in queue_b["stations"]} == {b.station_id}
    assert queue_a["business"]["code"] == a.business_code
    assert queue_b["business"]["code"] == b.business_code


async def test_each_business_only_sees_its_own_services_and_team(client):
    a, b = await _two_shops(client)

    services_a = (await client.get(f"{OP}/services", headers=a.headers)).json()
    users_a = (await client.get(f"{OP}/users", headers=a.headers)).json()
    users_b = (await client.get(f"{OP}/users", headers=b.headers)).json()

    assert [s["id"] for s in services_a] == [a.service_id]
    assert [u["email"] for u in users_a] == [a.email]
    assert [u["email"] for u in users_b] == [b.email]


async def test_two_businesses_can_use_the_same_prefix_and_station_name(client):
    a, b = await _two_shops(client)  # ambos crean el servicio "A" y el puesto "Silla 1"
    assert a.service_id != b.service_id
    assert a.station_id != b.station_id


async def test_the_staff_queue_never_exposes_client_tokens(client):
    owner = await setup_shop(client)
    secret = "token-secreto-12345678"
    await take_ticket(client, owner, "Ana", token=secret)

    response = await client.get(f"{OP}/queue", headers=owner.headers)

    assert response.status_code == 200
    assert "Ana" in response.text  # el personal sí ve los nombres
    assert secret not in response.text
    assert "client_token" not in response.text