"""La prueba que se defiende en entrevista: varios operadores a la vez, cero duplicados.

Cada operador usa su propia sesión (su propia conexión a PostgreSQL), así que las
transacciones corren de verdad en paralelo.
"""

import asyncio
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.exceptions import StationUnavailableError
from app.models import Ticket, TicketEvent
from app.services import ticket_service
from tests.factories import make_business, make_service, make_station, make_ticket

LONG_AGO = datetime.now(UTC) - timedelta(hours=1)


async def _seed(maker, *, stations: int, tickets: int):
    async with maker() as s:
        business = await make_business(s)
        service = await make_service(s, business)
        station_ids = [(await make_station(s, business)).id for _ in range(stations)]
        for i in range(tickets):
            await make_ticket(s, business, service, created_at=LONG_AGO + timedelta(seconds=i))
        await s.commit()
        return business.id, station_ids


async def _call(maker, business_id, station_id):
    async with maker() as s:
        result = await ticket_service.call_next(
            s, business_id=business_id, station_id=station_id, service_date=date.today()
        )
        await s.commit()
        return result


@pytest.mark.parametrize(
    ("stations", "tickets"),
    [(5, 3), (8, 8), (3, 10)],
    ids=["mas-operadores-que-turnos", "igual-numero", "mas-turnos-que-operadores"],
)
async def test_concurrent_call_next_never_duplicates(engine, stations, tickets):
    maker = async_sessionmaker(engine, expire_on_commit=False)
    business_id, station_ids = await _seed(maker, stations=stations, tickets=tickets)

    results = await asyncio.gather(*(_call(maker, business_id, sid) for sid in station_ids))

    called = [r for r in results if r is not None]
    expected = min(stations, tickets)
    # Ni turnos repetidos ni puestos repetidos
    assert len(called) == expected
    assert len({r.ticket_id for r in called}) == expected
    assert len({r.station_id for r in called}) == expected
    assert results.count(None) == stations - expected
    # La versión de la fila del negocio sale 1, 2, 3... sin saltos ni repeticiones
    assert sorted(r.queue_version for r in called) == list(range(1, expected + 1))

    async with maker() as s:
        by_status = dict((await s.execute(select(Ticket.status, func.count()).group_by(Ticket.status))).all())
        assert by_status.get("called", 0) == expected
        assert by_status.get("waiting", 0) == tickets - expected
        events = (await s.execute(select(func.count()).select_from(TicketEvent))).scalar_one()
        assert events == expected


async def test_same_station_called_concurrently_only_one_wins(engine):
    maker = async_sessionmaker(engine, expire_on_commit=False)
    business_id, station_ids = await _seed(maker, stations=1, tickets=4)

    results = await asyncio.gather(
        *(_call(maker, business_id, station_ids[0]) for _ in range(4)),
        return_exceptions=True,
    )

    winners = [r for r in results if not isinstance(r, BaseException)]
    errors = [r for r in results if isinstance(r, BaseException)]
    assert len(winners) == 1
    assert all(isinstance(e, StationUnavailableError) for e in errors)


async def test_call_next_skips_a_ticket_locked_by_another_transaction(engine):
    """Esto es lo que SKIP LOCKED aporta: no esperar por una fila que otro ya tiene tomada.

    Un operador A tiene el primer turno bloqueado (transacción abierta). El operador B
    debe recibir el SEGUNDO turno de inmediato, sin quedarse esperando a A.
    """
    from app.repositories import ticket_repository

    maker = async_sessionmaker(engine, expire_on_commit=False)
    business_id, station_ids = await _seed(maker, stations=1, tickets=2)

    async with maker() as operator_a:
        locked = await ticket_repository.lock_next_waiting(
            operator_a, business_id=business_id, service_date=date.today(), service_ids=[]
        )
        assert locked is not None  # A tiene el turno 1 bloqueado y sigue sin hacer commit

        async with asyncio.timeout(3):  # sin SKIP LOCKED, B se quedaría esperando aquí
            result = await _call(maker, business_id, station_ids[0])

        assert result is not None
        assert result.ticket_id != locked.id
        await operator_a.rollback()

    async with maker() as s:
        statuses = (
            await s.execute(select(Ticket.id, Ticket.status).order_by(Ticket.created_at))
        ).all()
    assert [st for _, st in statuses] == ["waiting", "called"]
