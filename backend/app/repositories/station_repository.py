import uuid

from sqlalchemy import and_, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Station, StationService, Ticket


async def lock_station(session: AsyncSession, *, business_id: uuid.UUID, station_id: uuid.UUID):
    """Bloquea la fila del puesto (FOR UPDATE) y devuelve (id, status), o None.

    Dos llamadas simultáneas al MISMO puesto se ponen en fila; puestos distintos no se estorban.
    """
    stmt = (
        select(Station.id, Station.status)
        .where(Station.id == station_id, Station.business_id == business_id)
        .with_for_update()
    )
    return (await session.execute(stmt)).one_or_none()


async def served_service_ids(session: AsyncSession, station_id: uuid.UUID) -> list[uuid.UUID]:
    stmt = select(StationService.service_id).where(StationService.station_id == station_id)
    return list((await session.execute(stmt)).scalars().all())


async def set_status(session: AsyncSession, station_id: uuid.UUID, status: str) -> None:
    await session.execute(
        update(Station)
        .where(Station.id == station_id)
        .values(status=status)
        .execution_options(synchronize_session=False)
    )


async def release_if_busy(session: AsyncSession, station_id: uuid.UUID) -> None:
    """busy -> available. Si el puesto fue pausado o está offline, NO se toca."""
    await session.execute(
        update(Station)
        .where(Station.id == station_id, Station.status == "busy")
        .values(status="available")
        .execution_options(synchronize_session=False)
    )


async def count_serving(session: AsyncSession, business_id: uuid.UUID) -> int:
    """Puestos que están atendiendo o pueden atender (no pausados ni offline)."""
    stmt = select(func.count()).select_from(Station).where(
        Station.business_id == business_id, Station.status.in_(["available", "busy"])
    )
    return (await session.execute(stmt)).scalar_one()


async def insert(session: AsyncSession, *, business_id: uuid.UUID, name: str) -> Station:
    station = Station(business_id=business_id, name=name)
    session.add(station)
    await session.flush()
    return station


async def list_with_current_ticket(
    session: AsyncSession, business_id: uuid.UUID, station_id: uuid.UUID | None = None
):
    """Puestos del negocio con el código del turno que tienen en este momento (si hay)."""
    stmt = (
        select(Station.id, Station.name, Station.status, Ticket.display_code.label("current_ticket"))
        .outerjoin(
            Ticket,
            and_(Ticket.station_id == Station.id, Ticket.status.in_(["called", "in_service"])),
        )
        .where(Station.business_id == business_id)
        .order_by(Station.name)
    )
    if station_id is not None:
        stmt = stmt.where(Station.id == station_id)
    return (await session.execute(stmt)).all()