"""Casos de uso del personal del local. Todo recibe business_id del usuario autenticado:
nunca de la petición, así un operador no puede apuntar a otro negocio."""

import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import local_today
from app.core.constants import StationStatus
from app.core.exceptions import (
    BusinessNotFoundError,
    ServicePrefixInUseError,
    StationBusyError,
    StationNameInUseError,
    StationNotFoundError,
    StationUnavailableError,
)
from app.repositories import (
    business_repository,
    service_repository,
    station_repository,
    ticket_repository,
    user_repository,
)
from app.schemas.business import BusinessState
from app.schemas.service import ServiceOut
from app.schemas.station import StationOut
from app.schemas.ticket import OperatorQueue, OperatorTicket, StationRef
from app.services import ticket_service

PREFIX_INDEX = "uq_services_business_prefix"
STATION_NAME_INDEX = "uq_stations_business_name"


# ---------- el local ----------


async def get_business_state(session: AsyncSession, business_id: uuid.UUID) -> BusinessState:
    row = await business_repository.get_by_id(session, business_id)
    if row is None:
        raise BusinessNotFoundError()
    return BusinessState(
        code=row.code,
        name=row.name,
        is_open=row.is_open,
        accepts_tickets=row.accepts_tickets,
        queue_version=row.queue_version,
    )


async def update_business_flags(
    session: AsyncSession,
    business_id: uuid.UUID,
    *,
    is_open: bool | None = None,
    accepts_tickets: bool | None = None,
) -> BusinessState:
    await business_repository.set_flags(
        session, business_id, is_open=is_open, accepts_tickets=accepts_tickets
    )
    await business_repository.bump_queue_version(session, business_id)
    return await get_business_state(session, business_id)


# ---------- servicios y puestos ----------


async def list_services(session: AsyncSession, business_id: uuid.UUID) -> list[ServiceOut]:
    rows = await service_repository.list_all(session, business_id)
    return [ServiceOut.model_validate(r, from_attributes=True) for r in rows]


async def create_service(
    session: AsyncSession,
    *,
    business_id: uuid.UUID,
    name: str,
    prefix: str,
    avg_duration_min: int,
) -> ServiceOut:
    try:
        async with session.begin_nested():
            service = await service_repository.insert(
                session,
                business_id=business_id,
                name=name,
                prefix=prefix,
                avg_duration_min=avg_duration_min,
            )
    except IntegrityError as exc:
        if PREFIX_INDEX in str(exc):
            raise ServicePrefixInUseError(f"El prefijo {prefix} ya lo usa otro servicio") from exc
        raise
    return ServiceOut(
        id=service.id, name=name, prefix=prefix, avg_duration_min=avg_duration_min, is_active=True
    )


def _station_out(row) -> StationOut:
    return StationOut(
        id=row.id, name=row.name, status=row.status, current_ticket=row.current_ticket
    )


async def list_stations(session: AsyncSession, business_id: uuid.UUID) -> list[StationOut]:
    rows = await station_repository.list_with_current_ticket(session, business_id)
    return [_station_out(r) for r in rows]


async def create_station(
    session: AsyncSession, *, business_id: uuid.UUID, name: str
) -> StationOut:
    try:
        async with session.begin_nested():
            station = await station_repository.insert(session, business_id=business_id, name=name)
    except IntegrityError as exc:
        if STATION_NAME_INDEX in str(exc):
            raise StationNameInUseError(f"Ya existe un puesto llamado {name}") from exc
        raise
    return StationOut(id=station.id, name=name, status=StationStatus.AVAILABLE, current_ticket=None)


async def _get_station_out(
    session: AsyncSession, business_id: uuid.UUID, station_id: uuid.UUID
) -> StationOut:
    rows = await station_repository.list_with_current_ticket(session, business_id, station_id)
    if not rows:
        raise StationNotFoundError()
    return _station_out(rows[0])


async def pause_station(
    session: AsyncSession, *, business_id: uuid.UUID, station_id: uuid.UUID
) -> StationOut:
    """available -> paused. Un puesto atendiendo no se pausa: primero se termina el turno."""
    station = await station_repository.lock_station(
        session, business_id=business_id, station_id=station_id
    )
    if station is None:
        raise StationNotFoundError()
    if station.status == StationStatus.BUSY.value:
        raise StationBusyError("El puesto está atendiendo: termina o cancela el turno primero")
    if station.status == StationStatus.OFFLINE.value:
        raise StationUnavailableError("El puesto está fuera de servicio")
    if station.status != StationStatus.PAUSED.value:
        await station_repository.set_status(session, station_id, StationStatus.PAUSED.value)
        await business_repository.bump_queue_version(session, business_id)
    return await _get_station_out(session, business_id, station_id)


async def resume_station(
    session: AsyncSession, *, business_id: uuid.UUID, station_id: uuid.UUID
) -> StationOut:
    """paused -> available. En cualquier otro estado no hace nada."""
    station = await station_repository.lock_station(
        session, business_id=business_id, station_id=station_id
    )
    if station is None:
        raise StationNotFoundError()
    if station.status == StationStatus.PAUSED.value:
        await station_repository.set_status(session, station_id, StationStatus.AVAILABLE.value)
        await business_repository.bump_queue_version(session, business_id)
    return await _get_station_out(session, business_id, station_id)


# ---------- la fila ----------


async def call_next(
    session: AsyncSession,
    *,
    business_id: uuid.UUID,
    station_id: uuid.UUID,
    actor_id: uuid.UUID,
) -> ticket_service.CalledTicket | None:
    business = await business_repository.get_by_id(session, business_id)
    if business is None:
        raise BusinessNotFoundError()
    return await ticket_service.call_next(
        session,
        business_id=business_id,
        station_id=station_id,
        service_date=local_today(business.timezone),
        actor_id=actor_id,
    )


def _operator_ticket(row) -> OperatorTicket:
    station = (
        StationRef(id=row.station_id, name=row.station_name)
        if row.station_id is not None and row.status in ("called", "in_service")
        else None
    )
    return OperatorTicket(
        id=row.id,
        display_code=row.display_code,
        status=row.status,
        client_name=row.client_name,
        service_name=row.service_name,
        priority=row.priority,
        requeue_count=row.requeue_count,
        created_at=row.created_at,
        called_at=row.called_at,
        started_at=row.started_at,
        station=station,
    )


async def get_queue(session: AsyncSession, business_id: uuid.UUID) -> OperatorQueue:
    business = await business_repository.get_by_id(session, business_id)
    if business is None:
        raise BusinessNotFoundError()
    today = local_today(business.timezone)
    waiting = await ticket_repository.list_for_operator(
        session, business_id=business_id, service_date=today, statuses=["waiting"]
    )
    in_progress = await ticket_repository.list_for_operator(
        session, business_id=business_id, service_date=today, statuses=["called", "in_service"]
    )
    return OperatorQueue(
        business=await get_business_state(session, business_id),
        waiting=[_operator_ticket(r) for r in waiting],
        in_progress=sorted(
            (_operator_ticket(r) for r in in_progress), key=lambda t: t.called_at or t.created_at
        ),
        stations=await list_stations(session, business_id),
        version=business.queue_version,
    )


# ---------- equipo ----------


async def list_users(session: AsyncSession, business_id: uuid.UUID):
    return await user_repository.list_for_business(session, business_id)