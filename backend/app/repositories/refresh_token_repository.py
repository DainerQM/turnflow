import uuid
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import RefreshToken


async def add(
    session: AsyncSession, *, user_id: uuid.UUID, token_hash: str, expires_at: datetime
) -> None:
    session.add(RefreshToken(user_id=user_id, token_hash=token_hash, expires_at=expires_at))
    await session.flush()


async def get_for_update(session: AsyncSession, token_hash: str):
    """Bloquea la fila: dos renovaciones simultáneas con el mismo token se ponen en fila."""
    stmt = (
        select(RefreshToken.id, RefreshToken.user_id, RefreshToken.expires_at, RefreshToken.revoked_at)
        .where(RefreshToken.token_hash == token_hash)
        .with_for_update()
    )
    return (await session.execute(stmt)).one_or_none()


async def revoke(session: AsyncSession, token_id: uuid.UUID) -> None:
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.id == token_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=func.now())
        .execution_options(synchronize_session=False)
    )


async def revoke_all_for_user(session: AsyncSession, user_id: uuid.UUID) -> None:
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=func.now())
        .execution_options(synchronize_session=False)
    )