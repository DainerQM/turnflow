import uuid
from datetime import date

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import TicketStatus
from app.models import Business, Service, Station, Ticket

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


async def count_waiting(session: AsyncSession, *, business_id: uuid.UUID, service_date: date) -> int:
    stmt = select(func.count()).select_from(Ticket).where(
        Ticket.business_id == business_id,
        Ticket.service_date == service_date,
        Ticket.status == TicketStatus.WAITING.value,
    )
    return (await session.execute(stmt)).scalar_one()


async def get_by_public_id(session: AsyncSession, public_id: str):
    """(id, business_id, client_token, status) o None."""
    stmt = select(Ticket.id, Ticket.business_id, Ticket.client_token, Ticket.status).where(
        Ticket.public_id == public_id
    )
    return (await session.execute(stmt)).one_or_none()


async def get_snapshot_row(session: AsyncSession, public_id: str):
    """Todo lo necesario para pintar la pantalla del cliente, en una sola consulta."""
    stmt = (
        select(
            Ticket.id,
            Ticket.public_id,
            Ticket.display_code,
            Ticket.status,
            Ticket.business_id,
            Ticket.service_date,
            Ticket.priority,
            Ticket.created_at,
            Service.id.label("service_id"),
            Service.name.label("service_name"),
            Station.id.label("station_id"),
            Station.name.label("station_name"),
            Business.queue_version,
        )
        .join(Service, Service.id == Ticket.service_id)
        .join(Business, Business.id == Ticket.business_id)
        .outerjoin(Station, Station.id == Ticket.station_id)
        .where(Ticket.public_id == public_id)
    )
    return (await session.execute(stmt)).one_or_none()


async def durations_ahead(
    session: AsyncSession,
    *,
    business_id: uuid.UUID,
    service_date: date,
    priority: int,
    created_at,
    ticket_id: uuid.UUID,
) -> list[int]:
    """Duración promedio de cada turno en espera que va ANTES que el dado.

    Usa el mismo orden que lock_next_waiting (prioridad, antigüedad, id): lo que se
    muestra al cliente es exactamente el orden en que se llamará.
    """
    before = or_(
        Ticket.priority > priority,
        and_(Ticket.priority == priority, Ticket.created_at < created_at),
        and_(Ticket.priority == priority, Ticket.created_at == created_at, Ticket.id < ticket_id),
    )
    stmt = (
        select(Service.avg_duration_min)
        .select_from(Service)
        .join(Ticket, Ticket.service_id == Service.id)
        .where(
            Ticket.business_id == business_id,
            Ticket.service_date == service_date,
            Ticket.status == TicketStatus.WAITING.value,
            before,
        )
    )
    return list((await session.execute(stmt)).scalars().all())


async def last_called_code(
    session: AsyncSession, *, business_id: uuid.UUID, service_date: date
) -> str | None:
    """Código del último turno llamado hoy (el "número actual" de la pantalla)."""
    stmt = (
        select(Ticket.display_code)
        .where(
            Ticket.business_id == business_id,
            Ticket.service_date == service_date,
            Ticket.called_at.is_not(None),
        )
        .order_by(Ticket.called_at.desc(), Ticket.id)
        .limit(1)
    )
    return (await session.execute(stmt)).scalar_one_or_none()


async def list_for_operator(
    session: AsyncSession, *, business_id: uuid.UUID, service_date: date, statuses: list[str]
):
    """Turnos con los datos que SOLO ve el personal (nombre del cliente), en orden de llamado."""
    stmt = (
        select(
            Ticket.id,
            Ticket.display_code,
            Ticket.status,
            Ticket.client_name,
            Ticket.priority,
            Ticket.requeue_count,
            Ticket.created_at,
            Ticket.called_at,
            Ticket.started_at,
            Service.name.label("service_name"),
            Station.id.label("station_id"),
            Station.name.label("station_name"),
        )
        .join(Service, Service.id == Ticket.service_id)
        .outerjoin(Station, Station.id == Ticket.station_id)
        .where(
            Ticket.business_id == business_id,
            Ticket.service_date == service_date,
            Ticket.status.in_(statuses),
        )
        .order_by(Ticket.priority.desc(), Ticket.created_at, Ticket.id)
    )
    return (await session.execute(stmt)).all()