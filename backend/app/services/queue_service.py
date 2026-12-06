"""Lecturas para las pantallas públicas (el cliente). No modifican nada."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import local_today
from app.core.constants import TicketStatus
from app.core.exceptions import BusinessNotFoundError, TicketNotFoundError
from app.repositories import (
    business_repository,
    service_repository,
    station_repository,
    ticket_repository,
)
from app.schemas.business import BusinessPublic, ServicePublic
from app.schemas.ticket import ServiceRef, StationRef, TicketSnapshot
from app.services.wait_time_estimator import estimate_wait_minutes

HAS_STATION = {TicketStatus.CALLED.value, TicketStatus.IN_SERVICE.value}


async def get_business_public(session: AsyncSession, code: str) -> BusinessPublic:
    business = await business_repository.get_by_code(session, code)
    if business is None:
        raise BusinessNotFoundError()
    services = await service_repository.list_active(session, business.id)
    waiting = await ticket_repository.count_waiting(
        session, business_id=business.id, service_date=local_today(business.timezone)
    )
    return BusinessPublic(
        code=business.code,
        name=business.name,
        is_open=business.is_open,
        accepts_tickets=business.accepts_tickets,
        waiting_count=waiting,
        services=[
            ServicePublic(id=s.id, name=s.name, prefix=s.prefix, avg_duration_min=s.avg_duration_min)
            for s in services
        ],
    )


async def get_ticket_snapshot(session: AsyncSession, public_id: str) -> TicketSnapshot:
    row = await ticket_repository.get_snapshot_row(session, public_id)
    if row is None:
        raise TicketNotFoundError()

    current = await ticket_repository.last_called_code(
        session, business_id=row.business_id, service_date=row.service_date
    )

    ahead = 0
    estimated: int | None = None
    if row.status == TicketStatus.WAITING.value:
        durations = await ticket_repository.durations_ahead(
            session,
            business_id=row.business_id,
            service_date=row.service_date,
            priority=row.priority,
            created_at=row.created_at,
            ticket_id=row.id,
        )
        stations = await station_repository.count_serving(session, row.business_id)
        ahead = len(durations)
        estimated = estimate_wait_minutes(durations, stations)

    station = (
        StationRef(id=row.station_id, name=row.station_name)
        if row.station_id is not None and row.status in HAS_STATION
        else None
    )
    return TicketSnapshot(
        public_id=row.public_id,
        display_code=row.display_code,
        status=row.status,
        service=ServiceRef(id=row.service_id, name=row.service_name),
        station=station,
        current_number=current,
        ahead=ahead,
        estimated_wait_min=estimated,
        version=row.queue_version,
    )
