"""Atajos para las pruebas de la API: registrar locales, iniciar sesión, tomar turnos."""

import uuid
from types import SimpleNamespace

API = "/api/v1"
PASSWORD = "contraseña-segura-123"


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def cookie_header(raw_token: str) -> dict[str, str]:
    """Cabecera Cookie explícita: así cada prueba controla qué sesión presenta."""
    return {"Cookie": f"refresh_token={raw_token}"}


def refresh_cookie(response) -> str:
    """Valor de la cookie refresh_token que el servidor puso en la respuesta."""
    for header in response.headers.get_list("set-cookie"):
        if header.startswith("refresh_token="):
            return header.split(";", 1)[0].split("=", 1)[1]
    raise AssertionError("La respuesta no trae la cookie refresh_token")


async def register(client, *, email=None, business_name="Barbería Central", password=PASSWORD):
    email = email or f"dueno-{uuid.uuid4().hex[:8]}@example.com"
    response = await client.post(
        f"{API}/auth/register",
        json={"business_name": business_name, "email": email, "password": password},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    return SimpleNamespace(
        email=email,
        password=password,
        token=body["access_token"],
        headers=bearer(body["access_token"]),
        refresh=refresh_cookie(response),
        user_id=body["user"]["id"],
        business_code=body["business"]["code"],
        response=response,
    )


async def setup_shop(client, *, open_=True, **register_kwargs):
    """Dueño registrado + un servicio (A, 20 min) + un puesto, y el local abierto."""
    owner = await register(client, **register_kwargs)
    service = await client.post(
        f"{API}/operator/services",
        json={"name": "Corte", "prefix": "A", "avg_duration_min": 20},
        headers=owner.headers,
    )
    assert service.status_code == 201, service.text
    station = await client.post(
        f"{API}/operator/stations", json={"name": "Silla 1"}, headers=owner.headers
    )
    assert station.status_code == 201, station.text
    if open_:
        opened = await client.post(f"{API}/operator/business/open", headers=owner.headers)
        assert opened.status_code == 200, opened.text
    owner.service_id = service.json()["id"]
    owner.station_id = station.json()["id"]
    return owner


async def take_ticket(client, shop, name="Ana", token=None):
    token = token or uuid.uuid4().hex
    response = await client.post(
        f"{API}/public/businesses/{shop.business_code}/tickets",
        json={"service_id": shop.service_id, "client_name": name, "client_token": token},
    )
    assert response.status_code == 201, response.text
    ticket = response.json()
    ticket["client_token"] = token
    return ticket


async def call_next(client, shop):
    return await client.post(
        f"{API}/operator/stations/{shop.station_id}/call-next", headers=shop.headers
    )