from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from app.core.constants import TicketStatus
from app.models import User
from tests.factories import make_business, make_service, make_station, make_ticket


async def _setup(session):
    business = await make_business(session)
    service = await make_service(session, business)
    return business, service


async def test_ticket_rejects_unknown_status(session):
    business, service = await _setup(session)
    with pytest.raises(IntegrityError):
        await make_ticket(session, business, service, status="volando")


async def test_ticket_number_is_unique_per_day(session):
    business, service = await _setup(session)
    await make_ticket(session, business, service, ticket_number=1)
    with pytest.raises(IntegrityError):
        await make_ticket(session, business, service, ticket_number=1)


async def test_client_cannot_hold_two_active_tickets(session):
    business, service = await _setup(session)
    await make_ticket(session, business, service, client_token="dispositivo-1")
    with pytest.raises(IntegrityError):
        await make_ticket(session, business, service, client_token="dispositivo-1")


async def test_client_can_take_a_new_ticket_after_finishing(session):
    business, service = await _setup(session)
    await make_ticket(
        session, business, service,
        client_token="dispositivo-1", status=TicketStatus.COMPLETED.value,
    )
    await make_ticket(session, business, service, client_token="dispositivo-1")


async def test_same_device_can_queue_in_different_businesses(session):
    business_a, service_a = await _setup(session)
    business_b = await make_business(session)
    service_b = await make_service(session, business_b)
    await make_ticket(session, business_a, service_a, client_token="dispositivo-1")
    await make_ticket(session, business_b, service_b, client_token="dispositivo-1")


async def test_station_serves_one_ticket_at_a_time(session):
    business, service = await _setup(session)
    station = await make_station(session, business)
    await make_ticket(
        session, business, service,
        station_id=station.id, status=TicketStatus.CALLED.value,
    )
    with pytest.raises(IntegrityError):
        await make_ticket(
            session, business, service,
            station_id=station.id, status=TicketStatus.IN_SERVICE.value,
        )


async def test_station_can_keep_many_finished_tickets(session):
    business, service = await _setup(session)
    station = await make_station(session, business)
    for _ in range(3):
        await make_ticket(
            session, business, service,
            station_id=station.id, status=TicketStatus.COMPLETED.value,
        )


async def test_requeue_limit_is_enforced_by_the_database(session):
    business, service = await _setup(session)
    with pytest.raises(IntegrityError):
        await make_ticket(session, business, service, requeue_count=2)


async def test_ticket_dates_must_be_coherent(session):
    business, service = await _setup(session)
    now = datetime.now(UTC)
    with pytest.raises(IntegrityError):
        await make_ticket(
            session, business, service,
            created_at=now, called_at=now - timedelta(hours=1),
        )


async def test_service_prefix_is_unique_per_business(session):
    business, _ = await _setup(session)
    with pytest.raises(IntegrityError):
        await make_service(session, business, name="Barba", prefix="A")


async def test_service_duration_must_be_positive(session):
    business = await make_business(session)
    with pytest.raises(IntegrityError):
        await make_service(session, business, avg_duration_min=0)


async def test_user_email_is_unique_ignoring_case(session):
    business = await make_business(session)
    session.add(User(business_id=business.id, email="Ana@Correo.com", password_hash="x"))
    await session.flush()
    session.add(User(business_id=business.id, email="ana@correo.com", password_hash="x"))
    with pytest.raises(IntegrityError):
        await session.flush()


async def test_user_role_must_be_valid(session):
    business = await make_business(session)
    session.add(User(business_id=business.id, email="a@b.com", password_hash="x", role="dios"))
    with pytest.raises(IntegrityError):
        await session.flush()