import itertools
import secrets
from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Business, Service, Station, Ticket

_numbers = itertools.count(1)


async def _save(session: AsyncSession, obj):
    session.add(obj)
    await session.flush()
    return obj


async def make_business(session: AsyncSession, **overrides) -> Business:
    code = overrides.pop("code", secrets.token_hex(3).upper())
    data = {"code": code, "name": "Barbería Demo", "slug": f"demo-{code.lower()}"}
    data.update(overrides)
    return await _save(session, Business(**data))


async def make_service(session: AsyncSession, business: Business, **overrides) -> Service:
    data = {"business_id": business.id, "name": "Corte", "prefix": "A", "avg_duration_min": 20}
    data.update(overrides)
    return await _save(session, Service(**data))


async def make_station(session: AsyncSession, business: Business, **overrides) -> Station:
    data = {"business_id": business.id, "name": f"Silla {secrets.token_hex(2)}"}
    data.update(overrides)
    return await _save(session, Station(**data))


async def make_ticket(
    session: AsyncSession, business: Business, service: Service, **overrides
) -> Ticket:
    number = overrides.pop("ticket_number", next(_numbers))
    data = {
        "public_id": secrets.token_urlsafe(16),
        "business_id": business.id,
        "service_id": service.id,
        "service_date": date.today(),
        "ticket_number": number,
        "display_code": f"{service.prefix}-{number:03d}",
        "client_name": "Cliente",
        "client_token": secrets.token_hex(16),
    }
    data.update(overrides)
    return await _save(session, Ticket(**data))