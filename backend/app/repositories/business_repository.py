import uuid

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Business


async def get_intake_state(session: AsyncSession, business_id: uuid.UUID):
    """(id, is_open, accepts_tickets) o None si no existe."""
    stmt = select(Business.id, Business.is_open, Business.accepts_tickets).where(
        Business.id == business_id
    )
    return (await session.execute(stmt)).one_or_none()


async def bump_queue_version(session: AsyncSession, business_id: uuid.UUID) -> int:
    """Incrementa y devuelve la versión de la fila del negocio.

    El UPDATE bloquea la fila hasta el commit, así que las versiones salen
    estrictamente crecientes y sin repetirse (base de la sincronización en tiempo real).
    """
    stmt = (
        update(Business)
        .where(Business.id == business_id)
        .values(queue_version=Business.queue_version + 1)
        .returning(Business.queue_version)
        .execution_options(synchronize_session=False)
    )
    return (await session.execute(stmt)).scalar_one()


async def get_by_code(session: AsyncSession, code: str):
    """Busca por código corto (se guardan en mayúsculas). Devuelve la fila o None."""
    stmt = select(
        Business.id, Business.code, Business.name, Business.is_open,
        Business.accepts_tickets, Business.timezone,
    ).where(Business.code == code.strip().upper())
    return (await session.execute(stmt)).one_or_none()

async def create(session: AsyncSession, *, code: str, name: str, slug: str) -> Business:
    business = Business(code=code, name=name, slug=slug)
    session.add(business)
    await session.flush()
    return business


async def get_by_id(session: AsyncSession, business_id: uuid.UUID):
    stmt = select(
        Business.id, Business.code, Business.name, Business.is_open,
        Business.accepts_tickets, Business.timezone, Business.queue_version,
    ).where(Business.id == business_id)
    return (await session.execute(stmt)).one_or_none()


async def set_flags(
    session: AsyncSession,
    business_id: uuid.UUID,
    *,
    is_open: bool | None = None,
    accepts_tickets: bool | None = None,
) -> None:
    values = {
        key: value
        for key, value in {"is_open": is_open, "accepts_tickets": accepts_tickets}.items()
        if value is not None
    }
    if not values:
        return
    await session.execute(
        update(Business)
        .where(Business.id == business_id)
        .values(**values)
        .execution_options(synchronize_session=False)
    )