import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.core.exceptions import (
    AlreadyHasActiveTicketError,
    BusinessClosedError,
    ServiceNotFoundError,
    StationNotFoundError,
    StationUnavailableError,
)
from app.models import Business, Station, StationService, Ticket, TicketEvent
from app.services import ticket_service
from tests.factories import make_business, make_service, make_station, make_ticket

TODAY = date.today()
LONG_AGO = datetime.now(UTC) - timedelta(hours=1)


async def _create(session, business, service, token="dispositivo-1"):
    return await ticket_service.create_ticket(
        session,
        business_id=business.id,
        service_id=service.id,
        client_name="Ana",
        client_token=token,
        service_date=TODAY,
    )


async def _call(session, business, station):
    return await ticket_service.call_next(
        session, business_id=business.id, station_id=station.id, service_date=TODAY
    )


async def _ticket_row(session, ticket_id):
    stmt = select(Ticket.status, Ticket.station_id, Ticket.version, Ticket.called_at).where(
        Ticket.id == ticket_id
    )
    return (await session.execute(stmt)).one()


# ---------- crear turno ----------


async def test_numbers_are_sequential_per_service_and_prefixed(session):
    business = await make_business(session, is_open=True)
    corte = await make_service(session, business, prefix="A", name="Corte")
    barba = await make_service(session, business, prefix="B", name="Barba")

    codes = [
        (await _create(session, business, corte, "t1")).display_code,
        (await _create(session, business, corte, "t2")).display_code,
        (await _create(session, business, barba, "t3")).display_code,
        (await _create(session, business, corte, "t4")).display_code,
    ]
    assert codes == ["A-001", "A-002", "B-001", "A-003"]


@pytest.mark.parametrize("flags", [{"is_open": False}, {"is_open": True, "accepts_tickets": False}])
async def test_closed_business_rejects_tickets(session, flags):
    business = await make_business(session, **flags)
    service = await make_service(session, business)
    with pytest.raises(BusinessClosedError):
        await _create(session, business, service)


async def test_inactive_service_is_rejected(session):
    business = await make_business(session, is_open=True)
    service = await make_service(session, business, is_active=False)
    with pytest.raises(ServiceNotFoundError):
        await _create(session, business, service)


async def test_service_of_another_business_is_rejected(session):
    business = await make_business(session, is_open=True)
    other = await make_business(session, is_open=True)
    foreign_service = await make_service(session, other)
    with pytest.raises(ServiceNotFoundError):
        await _create(session, business, foreign_service)


async def test_client_cannot_take_a_second_active_ticket(session):
    business = await make_business(session, is_open=True)
    service = await make_service(session, business)
    await _create(session, business, service, "mismo")
    with pytest.raises(AlreadyHasActiveTicketError):
        await _create(session, business, service, "mismo")


async def test_creating_a_ticket_records_event_and_bumps_version(session):
    business = await make_business(session, is_open=True)
    service = await make_service(session, business)

    created = await _create(session, business, service)

    assert len(created.public_id) == 22
    assert created.status == "waiting"
    assert created.queue_version == 1
    events = (
        await session.execute(
            select(TicketEvent.from_status, TicketEvent.to_status, TicketEvent.actor_type).where(
                TicketEvent.ticket_id == created.ticket_id
            )
        )
    ).all()
    assert [tuple(e) for e in events] == [(None, "waiting", "client")]
    version = (
        await session.execute(select(Business.queue_version).where(Business.id == business.id))
    ).scalar_one()
    assert version == 1


async def test_client_can_take_a_new_ticket_after_completion(session):
    business = await make_business(session, is_open=True)
    service = await make_service(session, business)
    first = await _create(session, business, service, "mismo")
    await session.execute(
        update(Ticket).where(Ticket.id == first.ticket_id).values(status="completed")
    )
    second = await _create(session, business, service, "mismo")
    assert second.ticket_number == 2


# ---------- llamar siguiente ----------


async def test_call_next_returns_none_when_nobody_waits(session):
    business = await make_business(session)
    station = await make_station(session, business)
    assert await _call(session, business, station) is None


async def test_call_next_rejects_paused_station(session):
    business = await make_business(session)
    await make_service(session, business)
    station = await make_station(session, business, status="paused")
    with pytest.raises(StationUnavailableError):
        await _call(session, business, station)


async def test_call_next_rejects_unknown_station(session):
    business = await make_business(session)
    with pytest.raises(StationNotFoundError):
        await ticket_service.call_next(
            session, business_id=business.id, station_id=uuid.uuid4(), service_date=TODAY
        )


async def test_call_next_serves_oldest_first(session):
    business = await make_business(session)
    service = await make_service(session, business)
    tickets = [
        await make_ticket(
            session, business, service, created_at=LONG_AGO + timedelta(minutes=i)
        )
        for i in range(3)
    ]
    stations = [await make_station(session, business) for _ in range(3)]

    order = [(await _call(session, business, st)).ticket_id for st in stations]

    assert order == [t.id for t in tickets]


async def test_call_next_serves_higher_priority_first(session):
    business = await make_business(session)
    service = await make_service(session, business)
    await make_ticket(session, business, service, created_at=LONG_AGO, priority=0)
    urgent = await make_ticket(
        session, business, service, created_at=LONG_AGO + timedelta(minutes=5), priority=1
    )
    station = await make_station(session, business)

    called = await _call(session, business, station)

    assert called.ticket_id == urgent.id


async def test_call_next_only_serves_the_stations_services(session):
    business = await make_business(session)
    corte = await make_service(session, business, prefix="A", name="Corte")
    barba = await make_service(session, business, prefix="B", name="Barba")
    await make_ticket(session, business, corte, created_at=LONG_AGO)
    barba_ticket = await make_ticket(
        session, business, barba, created_at=LONG_AGO + timedelta(minutes=5)
    )
    station = await make_station(session, business)
    session.add(StationService(station_id=station.id, service_id=barba.id))
    await session.flush()

    called = await _call(session, business, station)

    assert called.ticket_id == barba_ticket.id


async def test_call_next_updates_ticket_station_and_event(session):
    business = await make_business(session)
    service = await make_service(session, business)
    ticket = await make_ticket(session, business, service)
    station = await make_station(session, business)

    called = await _call(session, business, station)

    row = await _ticket_row(session, ticket.id)
    assert row.status == "called"
    assert row.station_id == station.id
    assert row.version == 2
    assert row.called_at is not None
    assert called.queue_version == 1
    station_status = (
        await session.execute(select(Station.status).where(Station.id == station.id))
    ).scalar_one()
    assert station_status == "busy"
    event = (
        await session.execute(
            select(TicketEvent.from_status, TicketEvent.to_status, TicketEvent.actor_type).where(
                TicketEvent.ticket_id == ticket.id, TicketEvent.to_status == "called"
            )
        )
    ).one()
    assert tuple(event) == ("waiting", "called", "operator")


async def test_busy_station_cannot_call_again(session):
    business = await make_business(session)
    service = await make_service(session, business)
    await make_ticket(session, business, service)
    await make_ticket(session, business, service)
    station = await make_station(session, business)
    await _call(session, business, station)
    with pytest.raises(StationUnavailableError):
        await _call(session, business, station)
