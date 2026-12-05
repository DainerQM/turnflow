import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.core.constants import ActorType
from app.core.exceptions import ActionNotAllowedError, TicketNotFoundError
from app.models import Business, Station, Ticket, TicketEvent
from app.services import ticket_service
from app.services.ticket_state_machine import InvalidTransitionError, RequeueLimitExceededError
from tests.factories import make_business, make_service, make_station, make_ticket

TODAY = date.today()
LONG_AGO = datetime.now(UTC) - timedelta(hours=1)


async def _scenario(session, tickets=1):
    """Un local, un servicio, un puesto y N turnos esperando (el primero es el más antiguo)."""
    business = await make_business(session)
    service = await make_service(session, business)
    station = await make_station(session, business)
    made = [
        await make_ticket(session, business, service, created_at=LONG_AGO + timedelta(minutes=i))
        for i in range(tickets)
    ]
    return business, station, made


async def _call(session, business, station):
    return await ticket_service.call_next(
        session, business_id=business.id, station_id=station.id, service_date=TODAY
    )


async def _called(session):
    """Escenario con un turno ya llamado."""
    business, station, (ticket,) = await _scenario(session)
    await _call(session, business, station)
    return business, station, ticket


async def _in_service(session):
    business, station, ticket = await _called(session)
    await ticket_service.start_service(session, business_id=business.id, ticket_id=ticket.id)
    return business, station, ticket


async def _ticket(session, ticket_id):
    stmt = select(
        Ticket.status, Ticket.station_id, Ticket.version, Ticket.called_at, Ticket.started_at,
        Ticket.finished_at, Ticket.requeue_count, Ticket.priority,
    ).where(Ticket.id == ticket_id)
    return (await session.execute(stmt)).one()


async def _station_status(session, station_id):
    return (
        await session.execute(select(Station.status).where(Station.id == station_id))
    ).scalar_one()


async def _events(session, ticket_id):
    stmt = (
        select(TicketEvent.from_status, TicketEvent.to_status, TicketEvent.actor_type)
        .where(TicketEvent.ticket_id == ticket_id)
        .order_by(TicketEvent.id)
    )
    return [tuple(r) for r in (await session.execute(stmt)).all()]


# ---------- camino feliz ----------


async def test_full_cycle_waiting_to_completed(session):
    business, station, ticket = await _called(session)

    await ticket_service.start_service(session, business_id=business.id, ticket_id=ticket.id)
    assert await _station_status(session, station.id) == "busy"  # sigue ocupado atendiendo

    done = await ticket_service.complete_service(
        session, business_id=business.id, ticket_id=ticket.id
    )

    row = await _ticket(session, ticket.id)
    assert row.status == "completed"
    assert done.status == "completed"
    assert row.called_at <= row.started_at <= row.finished_at
    assert row.version == 4  # creado=1, called=2, in_service=3, completed=4
    assert await _station_status(session, station.id) == "available"
    assert await _events(session, ticket.id) == [
        ("waiting", "called", "operator"),
        ("called", "in_service", "operator"),
        ("in_service", "completed", "operator"),
    ]


async def test_every_operation_bumps_the_queue_version(session):
    business, station, (ticket,) = await _scenario(session)
    versions = [(await _call(session, business, station)).queue_version]
    for op in (ticket_service.start_service, ticket_service.complete_service):
        versions.append(
            (await op(session, business_id=business.id, ticket_id=ticket.id)).queue_version
        )
    assert versions == [1, 2, 3]


async def test_released_station_can_serve_the_next_ticket(session):
    business, station, (first, second) = await _scenario(session, tickets=2)
    await _call(session, business, station)
    await ticket_service.start_service(session, business_id=business.id, ticket_id=first.id)
    await ticket_service.complete_service(session, business_id=business.id, ticket_id=first.id)

    called = await _call(session, business, station)

    assert called.ticket_id == second.id


# ---------- ausente ----------


async def test_no_show_releases_the_station(session):
    business, station, ticket = await _called(session)

    await ticket_service.mark_no_show(session, business_id=business.id, ticket_id=ticket.id)

    row = await _ticket(session, ticket.id)
    assert row.status == "no_show"
    assert row.finished_at is not None
    assert await _station_status(session, station.id) == "available"


async def test_no_show_can_be_triggered_by_the_system(session):
    business, _, ticket = await _called(session)
    await ticket_service.mark_no_show(
        session, business_id=business.id, ticket_id=ticket.id, actor_type=ActorType.SYSTEM
    )
    assert (await _events(session, ticket.id))[-1] == ("called", "no_show", "system")


# ---------- reencolar ----------


async def test_requeue_sends_the_ticket_back_behind_the_others(session):
    business, station, (first, second) = await _scenario(session, tickets=2)
    await _call(session, business, station)  # llama a `first`

    await ticket_service.requeue_ticket(session, business_id=business.id, ticket_id=first.id)

    row = await _ticket(session, first.id)
    assert row.status == "waiting"
    assert row.station_id is None
    assert row.called_at is None
    assert row.requeue_count == 1
    assert row.priority == -1
    assert await _station_status(session, station.id) == "available"
    # El siguiente es `second`, aunque `first` llegó antes
    assert (await _call(session, business, station)).ticket_id == second.id


async def test_requeue_is_allowed_only_once(session):
    business, station, ticket = await _called(session)
    await ticket_service.requeue_ticket(session, business_id=business.id, ticket_id=ticket.id)
    await _call(session, business, station)  # lo vuelven a llamar

    with pytest.raises(RequeueLimitExceededError):
        await ticket_service.requeue_ticket(
            session, business_id=business.id, ticket_id=ticket.id
        )


# ---------- cancelar ----------


async def test_client_can_cancel_while_waiting(session):
    business, _, (ticket,) = await _scenario(session)
    await ticket_service.cancel_ticket(
        session, business_id=business.id, ticket_id=ticket.id, actor_type=ActorType.CLIENT
    )
    row = await _ticket(session, ticket.id)
    assert row.status == "cancelled"
    assert row.finished_at is not None


async def test_client_cannot_cancel_once_called(session):
    business, station, ticket = await _called(session)
    with pytest.raises(ActionNotAllowedError):
        await ticket_service.cancel_ticket(
            session, business_id=business.id, ticket_id=ticket.id, actor_type=ActorType.CLIENT
        )
    assert (await _ticket(session, ticket.id)).status == "called"
    assert await _station_status(session, station.id) == "busy"


@pytest.mark.parametrize("stage", ["called", "in_service"])
async def test_operator_cancel_releases_the_station(session, stage):
    business, station, ticket = await (_called(session) if stage == "called" else _in_service(session))
    await ticket_service.cancel_ticket(session, business_id=business.id, ticket_id=ticket.id)
    assert (await _ticket(session, ticket.id)).status == "cancelled"
    assert await _station_status(session, station.id) == "available"


# ---------- rechazos ----------


async def test_cannot_complete_a_ticket_that_was_never_started(session):
    business, _, ticket = await _called(session)
    with pytest.raises(InvalidTransitionError):
        await ticket_service.complete_service(session, business_id=business.id, ticket_id=ticket.id)


async def test_cannot_start_a_ticket_that_is_still_waiting(session):
    business, _, (ticket,) = await _scenario(session)
    with pytest.raises(InvalidTransitionError):
        await ticket_service.start_service(session, business_id=business.id, ticket_id=ticket.id)


@pytest.mark.parametrize(
    "operation",
    ["start_service", "complete_service", "mark_no_show", "requeue_ticket", "cancel_ticket"],
)
async def test_finished_tickets_accept_no_more_changes(session, operation):
    business, _, ticket = await _in_service(session)
    await ticket_service.complete_service(session, business_id=business.id, ticket_id=ticket.id)
    with pytest.raises(InvalidTransitionError):
        await getattr(ticket_service, operation)(
            session, business_id=business.id, ticket_id=ticket.id
        )


async def test_a_ticket_of_another_business_is_not_found(session):
    business, _, ticket = await _called(session)
    other = await make_business(session)
    with pytest.raises(TicketNotFoundError):
        await ticket_service.complete_service(session, business_id=other.id, ticket_id=ticket.id)
    with pytest.raises(TicketNotFoundError):
        await ticket_service.cancel_ticket(session, business_id=business.id, ticket_id=uuid.uuid4())


async def test_releasing_does_not_override_a_paused_station(session):
    business, station, ticket = await _in_service(session)
    await session.execute(update(Station).where(Station.id == station.id).values(status="paused"))

    await ticket_service.complete_service(session, business_id=business.id, ticket_id=ticket.id)

    assert await _station_status(session, station.id) == "paused"


async def test_business_version_is_untouched_by_failed_actions(session):
    business, _, (ticket,) = await _scenario(session)
    with pytest.raises(InvalidTransitionError):
        await ticket_service.complete_service(session, business_id=business.id, ticket_id=ticket.id)
    version = (
        await session.execute(select(Business.queue_version).where(Business.id == business.id))
    ).scalar_one()
    assert version == 0
