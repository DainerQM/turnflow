from types import SimpleNamespace

import httpx
import pytest
import pytest_asyncio
from argon2 import PasswordHasher
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core import security
from app.core.database import get_session
from app.core.rate_limit import limiter
from app.main import app
from tests.factories import make_business, make_service, make_station


@pytest.fixture(autouse=True)
def _fast_password_hashing(monkeypatch):
    """Argon2 está hecho para ser lento; en las pruebas se usan parámetros mínimos."""
    fast = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
    monkeypatch.setattr(security, "_hasher", lambda: fast)
    security.dummy_hash.cache_clear()
    yield
    security.dummy_hash.cache_clear()


@pytest.fixture(autouse=True)
def _rate_limit_off():
    """Por defecto los límites de intentos están apagados: todas las pruebas comparten IP."""
    previous = limiter.enabled
    limiter.enabled = False
    limiter.reset()
    yield
    limiter.enabled = previous
    limiter.reset()


@pytest.fixture
def rate_limit_on():
    limiter.enabled = True
    limiter.reset()
    yield limiter


@pytest_asyncio.fixture
async def maker(engine):
    return async_sessionmaker(engine, expire_on_commit=False)


@pytest_asyncio.fixture
async def client(maker):
    """Cliente HTTP contra la app real, apuntando a la base de pruebas."""

    async def override():
        async with maker() as session:
            yield session

    app.dependency_overrides[get_session] = override
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        yield http
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def shop(maker):
    """Un local abierto con un servicio (20 min) y un puesto, ya confirmados en la base."""
    async with maker() as s:
        business = await make_business(s, is_open=True)
        service = await make_service(s, business, name="Corte", prefix="A", avg_duration_min=20)
        station = await make_station(s, business, name="Silla 1")
        await s.commit()
        return SimpleNamespace(
            code=business.code,
            business_id=business.id,
            service_id=service.id,
            station_id=station.id,
        )