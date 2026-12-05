"""Acciones simultáneas sobre los mismos turnos y puestos."""

import asyncio
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.models import Station, Ticket, TicketEvent
from app.services import ticket_service
from app.services.ticket_state_machine import InvalidTransitionError
from tests.factories import make_business, make_service, make_station, make_ticket

LONG_AGO = datetime.now(UTC) - timedelta(hours=1)


async def _seed(maker, *, stations, tickets):
    async with maker() as s:
        business = await make_business(s)
        service = await make_service(s, business)
        station_ids = [(await make_station(s, business)).id for _ in range(stations)]
        ticket_ids = [
            (await make_ticket(s, business, service, created_at=LONG_AGO + timedelta(seconds=i))).id
            for i in range(tickets)
        ]
        await s.commit()
        return business.id, station_ids, ticket_ids


async def _run(maker, fn, **kwargs):
    async with maker() as s:
        result = await fn(s, **kwargs)
        await s.commit()
        return result


async def test_complete_and_cancel_racing_on_the_same_ticket_only_one_wins(engine):
    maker = async_sessionmaker(engine, expire_on_commit=False)
    business_id, (station_id,), (ticket_id,) = await _seed(maker, stations=1, tickets=1)
    await _run(maker, ticket_service.call_next, business_id=business_id,
               station_id=station_id, service_date=date.today())
    await _run(maker, ticket_service.start_service, business_id=business_id, ticket_id=ticket_id)

    ops = [ticket_service.complete_service, ticket_service.complete_service,
           ticket_service.cancel_ticket, ticket_service.cancel_ticket]
    results = await asyncio.gather(
        *(_run(maker, op, business_id=business_id, ticket_id=ticket_id) for op in ops),
        return_exceptions=True,
    )

    winners = [r for r in results if not isinstance(r, BaseException)]
    errors = [r for r in results if isinstance(r, BaseException)]
    assert len(winners) == 1
    assert all(isinstance(e, InvalidTransitionError) for e in errors)

    async with maker() as s:
        final = (await s.execute(select(Ticket.status).where(Ticket.id == ticket_id))).scalar_one()
        assert final == winners[0].status
        terminal_events = (
            await s.execute(
                select(func.count()).select_from(TicketEvent).where(
                    TicketEvent.ticket_id == ticket_id,
                    TicketEvent.to_status.in_(["completed", "cancelled"]),
                )
            )
        ).scalar_one()
        assert terminal_events == 1
        station_status = (
            await s.execute(select(Station.status).where(Station.id == station_id))
        ).scalar_one()
        assert station_status == "available"


async def test_operators_working_in_parallel_serve_every_ticket_exactly_once(engine):
    """Prueba de carga corta: 4 operadores atienden 12 turnos de principio a fin."""
    maker = async_sessionmaker(engine, expire_on_commit=False)
    business_id, station_ids, ticket_ids = await _seed(maker, stations=4, tickets=12)

    async def operator(station_id):
        served = []
        while True:
            called = await _run(maker, ticket_service.call_next, business_id=business_id,
                                station_id=station_id, service_date=date.today())
            if called is None:
                return served
            await _run(maker, ticket_service.start_service, business_id=business_id,
                       ticket_id=called.ticket_id)
            await _run(maker, ticket_service.complete_service, business_id=business_id,
                       ticket_id=called.ticket_id)
            served.append(called.ticket_id)

    per_operator = await asyncio.gather(*(operator(sid) for sid in station_ids))

    served = [t for ids in per_operator for t in ids]
    assert sorted(served) == sorted(ticket_ids)  # todos atendidos, ninguno repetido

    async with maker() as s:
        statuses = dict((await s.execute(select(Ticket.status, func.count()).group_by(Ticket.status))).all())
        assert statuses == {"completed": 12}
        stations = dict((await s.execute(select(Station.status, func.count()).group_by(Station.status))).all())
        assert stations == {"available": 4}
        called_events = (
            await s.execute(
                select(TicketEvent.ticket_id, func.count()).where(TicketEvent.to_status == "called")
                .group_by(TicketEvent.ticket_id)
            )
        ).all()
        assert len(called_events) == 12 and all(n == 1 for _, n in called_events)
        total_events = (await s.execute(select(func.count()).select_from(TicketEvent))).scalar_one()
        assert total_events == 36  # llamado + inicio + fin por cada turno
