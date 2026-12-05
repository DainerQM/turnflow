import uuid
from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Index, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.constants import ActorType, TicketStatus
from app.models.base import Base, sql_in


class TicketEvent(Base):
    """Auditoría: una fila por cada transición de un turno."""

    __tablename__ = "ticket_events"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    ticket_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tickets.id", ondelete="CASCADE"))
    from_status: Mapped[str | None] = mapped_column(String(16), default=None)
    to_status: Mapped[str] = mapped_column(String(16))
    actor_type: Mapped[str] = mapped_column(String(16))
    actor_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, default=None)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint(
            f"from_status IS NULL OR from_status IN ({sql_in(TicketStatus)})", name="from_status"
        ),
        CheckConstraint(f"to_status IN ({sql_in(TicketStatus)})", name="to_status"),
        CheckConstraint(f"actor_type IN ({sql_in(ActorType)})", name="actor_type"),
        Index("ix_ticket_events_ticket_created", "ticket_id", "created_at"),
    )