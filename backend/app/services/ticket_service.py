"""Casos de uso sobre turnos. El que llama (API o prueba) hace el commit."""

import secrets
import uuid
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import local_today
from app.core.constants import ActorType, StationStatus, TicketStatus
from app.core.exceptions import (
    ActionNotAllowedError,
    AlreadyHasActiveTicketError,
    BusinessClosedError,
    BusinessNotFoundError,
    InvalidClientTokenError,
    ServiceNotFoundError,
    StationBusyError,
    StationNotFoundError,
    StationUnavailableError,
    TicketNotFoundError,
)
from app.repositories import (
    business_repository,
    counter_repository,
    service_repository,
    station_repository,
    ticket_event_repository,
    ticket_repository,
)
from app.services.ticket_state_machine import validate_transition

ONE_ACTIVE_PER_CLIENT_INDEX = "uq_tickets_one_active_per_client"


@dataclass(frozen=True)
class CreatedTicket:
    ticket_id: uuid.UUID
    public_id: str
    display_code: str
    ticket_number: int
    status: str
    queue_version: int


@dataclass(frozen=True)
class CalledTicket:
    ticket_id: uuid.UUID
    display_code: str
    station_id: uuid.UUID
    ticket_version: int
    queue_version: int
    called_at: datetime


async def create_ticket(
    session: AsyncSession,
    *,
    business_id: uuid.UUID,
    service_id: uuid.UUID,
    client_name: str,
    client_token: str,
    service_date: date,
) -> CreatedTicket:
    business = await business_repository.get_intake_state(session, business_id)
    if business is None:
        raise BusinessNotFoundError()
    if not (business.is_open and business.accepts_tickets):
        raise BusinessClosedError("El local no está recibiendo turnos")

    service = await service_repository.get_active(
        session, business_id=business_id, service_id=service_id
    )
    if service is None:
        raise ServiceNotFoundError()

    # Revisión rápida para dar un buen error; el índice único es la garantía real.
    if await ticket_repository.has_active_for_client(
        session, business_id=business_id, client_token=client_token
    ):
        raise AlreadyHasActiveTicketError()

    try:
        # Savepoint: si el insert falla, el número reservado también se revierte (sin huecos).
        async with session.begin_nested():
            number = await counter_repository.next_number(
                session,
                business_id=business_id,
                service_id=service_id,
                service_date=service_date,
            )
            ticket = await ticket_repository.insert(
                session,
                public_id=secrets.token_urlsafe(16),
                business_id=business_id,
                service_id=service_id,
                service_date=service_date,
                ticket_number=number,
                display_code=f"{service.prefix}-{number:03d}",
                client_name=client_name,
                client_token=client_token,
            )
    except IntegrityError as exc:
        if ONE_ACTIVE_PER_CLIENT_INDEX in str(exc):
            raise AlreadyHasActiveTicketError() from exc
        raise

    await ticket_event_repository.add(
        session,
        ticket_id=ticket.id,
        from_status=None,
        to_status=TicketStatus.WAITING.value,
        actor_type=ActorType.CLIENT.value,
    )
    queue_version = await business_repository.bump_queue_version(session, business_id)
    return CreatedTicket(
        ticket_id=ticket.id,
        public_id=ticket.public_id,
        display_code=ticket.display_code,
        ticket_number=ticket.ticket_number,
        status=ticket.status,
        queue_version=queue_version,
    )


async def call_next(
    session: AsyncSession,
    *,
    business_id: uuid.UUID,
    station_id: uuid.UUID,
    service_date: date,
    actor_id: uuid.UUID | None = None,
) -> CalledTicket | None:
    """Llama al siguiente turno para un puesto. Devuelve None si no hay nadie esperando."""
    station = await station_repository.lock_station(
        session, business_id=business_id, station_id=station_id
    )
    if station is None:
        raise StationNotFoundError()
    if station.status != StationStatus.AVAILABLE.value:
        raise StationUnavailableError(f"El puesto está {station.status}")
    if await ticket_repository.station_has_active(session, station_id):
        raise StationBusyError()

    # Sin servicios configurados, el puesto atiende todos los del negocio.
    service_ids = await station_repository.served_service_ids(session, station_id)

    waiting = await ticket_repository.lock_next_waiting(
        session,
        business_id=business_id,
        service_date=service_date,
        service_ids=service_ids,
    )
    if waiting is None:
        return None

    validate_transition(
        TicketStatus.WAITING, TicketStatus.CALLED, requeue_count=waiting.requeue_count
    )
    called = await ticket_repository.mark_called(
        session, ticket_id=waiting.id, station_id=station_id
    )
    await station_repository.set_status(session, station_id, StationStatus.BUSY.value)
    await ticket_event_repository.add(
        session,
        ticket_id=waiting.id,
        from_status=TicketStatus.WAITING.value,
        to_status=TicketStatus.CALLED.value,
        actor_type=ActorType.OPERATOR.value,
        actor_id=actor_id,
    )
    queue_version = await business_repository.bump_queue_version(session, business_id)
    return CalledTicket(
        ticket_id=called.id,
        display_code=called.display_code,
        station_id=station_id,
        ticket_version=called.version,
        queue_version=queue_version,
        called_at=called.called_at,
    )


@dataclass(frozen=True)
class TicketUpdate:
    ticket_id: uuid.UUID
    display_code: str
    status: str
    station_id: uuid.UUID | None
    ticket_version: int
    queue_version: int


async def _transition(
    session: AsyncSession,
    *,
    business_id: uuid.UUID,
    ticket_id: uuid.UUID,
    target: TicketStatus,
    actor_type: ActorType,
    actor_id: uuid.UUID | None,
    stamp: str | None = None,
    requeue: bool = False,
    release_station: bool = False,
    only_from: frozenset[TicketStatus] | None = None,
) -> TicketUpdate:
    """Pasos comunes de todo cambio de estado, en una sola transacción."""
    ticket = await ticket_repository.lock_ticket(
        session, business_id=business_id, ticket_id=ticket_id
    )
    if ticket is None:
        raise TicketNotFoundError()

    # Primero la máquina de estados (¿es posible?), después quién lo pide (¿se le permite?).
    # Así un turno ya terminado siempre responde "transición inválida", sea quien sea.
    validate_transition(ticket.status, target, requeue_count=ticket.requeue_count)
    if only_from is not None and TicketStatus(ticket.status) not in only_from:
        raise ActionNotAllowedError(f"Con el turno en estado {ticket.status} no se permite esta acción")

    updated = await ticket_repository.update_status(
        session, ticket_id=ticket_id, status=target.value, stamp=stamp, requeue=requeue
    )
    if release_station and ticket.station_id is not None:
        await station_repository.release_if_busy(session, ticket.station_id)
    await ticket_event_repository.add(
        session,
        ticket_id=ticket_id,
        from_status=ticket.status,
        to_status=target.value,
        actor_type=actor_type.value,
        actor_id=actor_id,
    )
    queue_version = await business_repository.bump_queue_version(session, business_id)
    return TicketUpdate(
        ticket_id=updated.id,
        display_code=updated.display_code,
        status=updated.status,
        station_id=updated.station_id,
        ticket_version=updated.version,
        queue_version=queue_version,
    )


async def start_service(
    session: AsyncSession, *, business_id: uuid.UUID, ticket_id: uuid.UUID,
    actor_id: uuid.UUID | None = None,
) -> TicketUpdate:
    """called -> in_service (el cliente se presentó). El puesto sigue ocupado."""
    return await _transition(
        session, business_id=business_id, ticket_id=ticket_id,
        target=TicketStatus.IN_SERVICE, actor_type=ActorType.OPERATOR, actor_id=actor_id,
        stamp="started_at",
    )


async def complete_service(
    session: AsyncSession, *, business_id: uuid.UUID, ticket_id: uuid.UUID,
    actor_id: uuid.UUID | None = None,
) -> TicketUpdate:
    """in_service -> completed. El puesto queda disponible."""
    return await _transition(
        session, business_id=business_id, ticket_id=ticket_id,
        target=TicketStatus.COMPLETED, actor_type=ActorType.OPERATOR, actor_id=actor_id,
        stamp="finished_at", release_station=True,
    )


async def mark_no_show(
    session: AsyncSession, *, business_id: uuid.UUID, ticket_id: uuid.UUID,
    actor_type: ActorType = ActorType.OPERATOR, actor_id: uuid.UUID | None = None,
) -> TicketUpdate:
    """called -> no_show (no se presentó). Lo puede disparar el operador o el sistema."""
    return await _transition(
        session, business_id=business_id, ticket_id=ticket_id,
        target=TicketStatus.NO_SHOW, actor_type=actor_type, actor_id=actor_id,
        stamp="finished_at", release_station=True,
    )


async def requeue_ticket(
    session: AsyncSession, *, business_id: uuid.UUID, ticket_id: uuid.UUID,
    actor_id: uuid.UUID | None = None,
) -> TicketUpdate:
    """called -> waiting (una sola vez). Vuelve a la fila, detrás de los demás."""
    return await _transition(
        session, business_id=business_id, ticket_id=ticket_id,
        target=TicketStatus.WAITING, actor_type=ActorType.OPERATOR, actor_id=actor_id,
        requeue=True, release_station=True,
    )


async def cancel_ticket(
    session: AsyncSession, *, business_id: uuid.UUID, ticket_id: uuid.UUID,
    actor_type: ActorType = ActorType.OPERATOR, actor_id: uuid.UUID | None = None,
) -> TicketUpdate:
    """-> cancelled. El cliente solo puede cancelar mientras espera; el operador, siempre."""
    only_from = frozenset({TicketStatus.WAITING}) if actor_type is ActorType.CLIENT else None
    return await _transition(
        session, business_id=business_id, ticket_id=ticket_id,
        target=TicketStatus.CANCELLED, actor_type=actor_type, actor_id=actor_id,
        stamp="finished_at", release_station=True, only_from=only_from,
    )


async def take_ticket(
    session: AsyncSession,
    *,
    business_code: str,
    service_id: uuid.UUID,
    client_name: str,
    client_token: str,
) -> CreatedTicket:
    """Toma de turno desde el código público del local (usa el día de SU zona horaria)."""
    business = await business_repository.get_by_code(session, business_code)
    if business is None:
        raise BusinessNotFoundError()
    return await create_ticket(
        session,
        business_id=business.id,
        service_id=service_id,
        client_name=client_name,
        client_token=client_token,
        service_date=local_today(business.timezone),
    )


async def cancel_by_client(
    session: AsyncSession, *, public_id: str, client_token: str
) -> TicketUpdate:
    """El cliente cancela su turno. Solo si presenta el mismo token con el que lo tomó."""
    ticket = await ticket_repository.get_by_public_id(session, public_id)
    if ticket is None:
        raise TicketNotFoundError()
    # compare_digest: tiempo constante, no filtra el token por diferencias de tiempo
    if not secrets.compare_digest(ticket.client_token.encode(), client_token.encode()):
        raise InvalidClientTokenError()
    return await cancel_ticket(
        session,
        business_id=ticket.business_id,
        ticket_id=ticket.id,
        actor_type=ActorType.CLIENT,
    )
