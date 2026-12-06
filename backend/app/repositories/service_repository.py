import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Service


async def get_active(session: AsyncSession, *, business_id: uuid.UUID, service_id: uuid.UUID):
    """(id, prefix, avg_duration_min) del servicio activo de ese negocio, o None."""
    stmt = select(Service.id, Service.prefix, Service.avg_duration_min).where(
        Service.id == service_id,
        Service.business_id == business_id,
        Service.is_active.is_(True),
    )
    return (await session.execute(stmt)).one_or_none()


async def list_active(session: AsyncSession, business_id: uuid.UUID):
    stmt = (
        select(Service.id, Service.name, Service.prefix, Service.avg_duration_min)
        .where(Service.business_id == business_id, Service.is_active.is_(True))
        .order_by(Service.prefix)
    )
    return (await session.execute(stmt)).all()
