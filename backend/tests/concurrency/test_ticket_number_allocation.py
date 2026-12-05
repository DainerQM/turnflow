import asyncio
from datetime import date

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.exceptions import AlreadyHasActiveTicketError
from app.services import ticket_service
from tests.factories import make_business, make_service


async def _seed(maker):
    async with maker() as s:
        business = await make_business(s, is_open=True)
        service = await make_service(s, business)
        await s.commit()
        return business.id, service.id


async def _create(maker, business_id, service_id, token):
    async with maker() as s:
        result = await ticket_service.create_ticket(
            s,
            business_id=business_id,
            service_id=service_id,
            client_name="Ana",
            client_token=token,
            service_date=date.today(),
        )
        await s.commit()
        return result


async def test_concurrent_ticket_numbers_have_no_gaps_or_repeats(engine):
    maker = async_sessionmaker(engine, expire_on_commit=False)
    business_id, service_id = await _seed(maker)

    results = await asyncio.gather(
        *(_create(maker, business_id, service_id, f"token-{i}") for i in range(10))
    )

    assert sorted(r.ticket_number for r in results) == list(range(1, 11))
    assert len({r.display_code for r in results}) == 10
    assert sorted(r.queue_version for r in results) == list(range(1, 11))


async def test_same_device_racing_gets_exactly_one_ticket_and_no_gap(engine):
    maker = async_sessionmaker(engine, expire_on_commit=False)
    business_id, service_id = await _seed(maker)

    results = await asyncio.gather(
        *(_create(maker, business_id, service_id, "mismo-dispositivo") for _ in range(5)),
        return_exceptions=True,
    )

    winners = [r for r in results if not isinstance(r, BaseException)]
    errors = [r for r in results if isinstance(r, BaseException)]
    assert len(winners) == 1
    assert all(isinstance(e, AlreadyHasActiveTicketError) for e in errors)

    # Los intentos fallidos no "gastaron" números: el siguiente turno es el 2.
    nxt = await _create(maker, business_id, service_id, "otro-dispositivo")
    assert nxt.ticket_number == 2
