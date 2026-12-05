import uuid
from datetime import date

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import TicketStatus
from app.models import Ticket

ACTIVE = (TicketStatus.WAITING.value, TicketStatus.CALLED.value, TicketStatus.IN_SERVICE.value)
HOLDS_STATION = (TicketStatus.CALLED.value, TicketStatus.IN_SERVICE.value)


async def has_active_for_client(
    session: AsyncSession, *, business_id: uuid.UUID, client_token: str
) -> bool:
    stmt = (
        select(Ticket.id)
        .where(
            Ticket.business_id == business_id,
            Ticket.client_token == client_token,
            Ticket.status.in_(ACTIVE),
        )
        .limit(1)
    )
    return (await session.execute(stmt)).first() is not None


async def station_has_active(session: AsyncSession, station_id: uuid.UUID) -> bool:
    stmt = (
        select(Ticket.id)
        .where(Ticket.station_id == station_id, Ticket.status.in_(HOLDS_STATION))
        .limit(1)
    )
    return (await session.execute(stmt)).first() is not None


async def insert(session: AsyncSession, **values) -> Ticket:
    ticket = Ticket(**values)
    session.add(ticket)
    await session.flush()  # aquí saltan los índices únicos si se viola alguno
    return ticket


async def lock_next_waiting(
    session: AsyncSession,
    *,
    business_id: uuid.UUID,
    service_date: date,
    service_ids: list[uuid.UUID],
):
    """Toma y bloquea el siguiente turno en espera: (id, status, requeue_count) o None.

    FOR UPDATE SKIP LOCKED: si otro operador ya tiene bloqueado el primer turno,
    esta consulta salta al siguiente en vez de esperar o repetirlo.
    """
    stmt = select(Ticket.id, Ticket.status, Ticket.requeue_count).where(
        Ticket.business_id == business_id,
        Ticket.status == TicketStatus.WAITING.value,
        Ticket.service_date == service_date,
    )
    if service_ids:
        stmt = stmt.where(Ticket.service_id.in_(service_ids))
    stmt = (
        stmt.order_by(Ticket.priority.desc(), Ticket.created_at, Ticket.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    return (await session.execute(stmt)).one_or_none()


async def mark_called(session: AsyncSession, *, ticket_id: uuid.UUID, station_id: uuid.UUID):
    """waiting -> called. Usa la hora de la base (now()) para respetar los CHECK de fechas."""
    stmt = (
        update(Ticket)
        .where(Ticket.id == ticket_id)
        .values(
            status=TicketStatus.CALLED.value,
            station_id=station_id,
            called_at=func.now(),
            version=Ticket.version + 1,
        )
        .returning(Ticket.id, Ticket.display_code, Ticket.version, Ticket.called_at)
        .execution_options(synchronize_session=False)
    )
    return (await session.execute(stmt)).one()


STAMPS = {"started_at", "finished_at"}


async def lock_ticket(session: AsyncSession, *, business_id: uuid.UUID, ticket_id: uuid.UUID):
    """Bloquea un turno (FOR UPDATE) y devuelve su estado actual, o None.

    Dos acciones simultáneas sobre el mismo turno se ponen en fila: la segunda
    vuelve a leer el estado ya cambiado y la máquina de estados la rechaza.
    """
    stmt = (
        select(
            Ticket.id,
            Ticket.status,
            Ticket.station_id,
            Ticket.requeue_count,
            Ticket.priority,
        )
        .where(Ticket.id == ticket_id, Ticket.business_id == business_id)
        .with_for_update()
    )
    return (await session.execute(stmt)).one_or_none()


async def update_status(
    session: AsyncSession,
    *,
    ticket_id: uuid.UUID,
    status: str,
    stamp: str | None = None,
    requeue: bool = False,
):
    """Cambia el estado, sube la versión y sella la fecha con now() de la base.

    requeue=True devuelve el turno a la fila: sin puesto, sin called_at, un reencolado
    más y prioridad -1 (queda detrás de todos los que no fueron reencolados).
    """
    if stamp is not None and stamp not in STAMPS:
        raise ValueError(f"stamp no permitido: {stamp}")
    values: dict = {"status": status, "version": Ticket.version + 1}
    if stamp:
        values[stamp] = func.now()
    if requeue:
        values.update(
            station_id=None,
            called_at=None,
            requeue_count=Ticket.requeue_count + 1,
            priority=Ticket.priority - 1,
        )
    stmt = (
        update(Ticket)
        .where(Ticket.id == ticket_id)
        .values(**values)
        .returning(Ticket.id, Ticket.display_code, Ticket.status, Ticket.version, Ticket.station_id)
        .execution_options(synchronize_session=False)
    )
    return (await session.execute(stmt)).one()
