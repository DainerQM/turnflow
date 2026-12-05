import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import TicketEvent


async def add(
    session: AsyncSession,
    *,
    ticket_id: uuid.UUID,
    from_status: str | None,
    to_status: str,
    actor_type: str,
    actor_id: uuid.UUID | None = None,
) -> None:
    session.add(
        TicketEvent(
            ticket_id=ticket_id,
            from_status=from_status,
            to_status=to_status,
            actor_type=actor_type,
            actor_id=actor_id,
        )
    )
    await session.flush()
