import uuid

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Station, StationService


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
