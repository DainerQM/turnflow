import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User

COLUMNS = (User.id, User.business_id, User.email, User.password_hash, User.role, User.is_active)


async def get_by_email(session: AsyncSession, email: str):
    """Busca sin distinguir mayúsculas (usa el índice único sobre lower(email))."""
    stmt = select(*COLUMNS).where(func.lower(User.email) == email.lower())
    return (await session.execute(stmt)).one_or_none()


async def get_by_id(session: AsyncSession, user_id: uuid.UUID):
    return (await session.execute(select(*COLUMNS).where(User.id == user_id))).one_or_none()


async def insert(
    session: AsyncSession, *, business_id: uuid.UUID, email: str, password_hash: str, role: str
) -> User:
    user = User(business_id=business_id, email=email, password_hash=password_hash, role=role)
    session.add(user)
    await session.flush()
    return user


async def list_for_business(session: AsyncSession, business_id: uuid.UUID):
    stmt = (
        select(User.id, User.email, User.role, User.is_active)
        .where(User.business_id == business_id)
        .order_by(User.email)
    )
    return (await session.execute(stmt)).all()