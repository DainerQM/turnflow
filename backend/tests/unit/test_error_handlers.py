"""Cada excepción de negocio debe salir como JSON uniforme y con el código HTTP correcto."""

import httpx
import pytest
from fastapi import FastAPI
from pydantic import BaseModel

from app.api.error_handlers import register_error_handlers
from app.core.constants import TicketStatus
from app.core.exceptions import (
    ActionNotAllowedError,
    AlreadyHasActiveTicketError,
    BusinessClosedError,
    BusinessNotFoundError,
    InvalidClientTokenError,
    StationBusyError,
    StationUnavailableError,
    TicketNotFoundError,
)
from app.services.ticket_state_machine import InvalidTransitionError, RequeueLimitExceededError

CASES = [
    (BusinessNotFoundError(), 404, "business_not_found"),
    (TicketNotFoundError(), 404, "ticket_not_found"),
    (BusinessClosedError("cerrado"), 409, "business_closed"),
    (AlreadyHasActiveTicketError(), 409, "already_has_active_ticket"),
    (StationUnavailableError(), 409, "station_unavailable"),
    (StationBusyError(), 409, "station_busy"),
    (ActionNotAllowedError(), 409, "action_not_allowed"),
    (InvalidClientTokenError(), 403, "invalid_client_token"),
    (InvalidTransitionError(TicketStatus.COMPLETED, TicketStatus.CALLED), 409, "invalid_transition"),
    (
        RequeueLimitExceededError(TicketStatus.CALLED, TicketStatus.WAITING, "ya reencolado"),
        409,
        "requeue_limit_exceeded",
    ),
]


class Payload(BaseModel):
    name: str
    age: int


def _app(exc: Exception | None = None) -> FastAPI:
    app = FastAPI()
    register_error_handlers(app)

    @app.get("/boom")
    async def boom():
        raise exc

    @app.post("/validate")
    async def validate(body: Payload):
        return body

    return app


async def _request(app: FastAPI, method: str, url: str, **kwargs) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.request(method, url, **kwargs)


@pytest.mark.parametrize(("exc", "status", "code"), CASES, ids=[c[2] for c in CASES])
async def test_business_errors_use_the_uniform_format(exc, status, code):
    response = await _request(_app(exc), "GET", "/boom")

    assert response.status_code == status
    body = response.json()
    assert set(body) == {"error"}
    assert body["error"]["code"] == code
    assert isinstance(body["error"]["message"], str) and body["error"]["message"]
    assert isinstance(body["error"]["details"], dict)


async def test_invalid_transition_reports_from_and_to():
    exc = InvalidTransitionError(TicketStatus.COMPLETED, TicketStatus.CALLED)
    body = (await _request(_app(exc), "GET", "/boom")).json()
    assert body["error"]["details"] == {"from": "completed", "to": "called"}


async def test_validation_errors_list_each_bad_field():
    response = await _request(_app(), "POST", "/validate", json={"name": "Ana", "age": "abc"})

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["details"]["errors"][0]["field"] == ["body", "age"]


async def test_unknown_route_uses_the_same_format():
    response = await _request(_app(), "GET", "/no-existe")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


async def test_wrong_method_uses_the_same_format():
    response = await _request(_app(), "GET", "/validate")
    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"
