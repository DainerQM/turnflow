import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.constants import TicketStatus
from app.models.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin, sql_in

ACTIVE_SQL = "'waiting', 'called', 'in_service'"
HOLDS_STATION_SQL = "'called', 'in_service'"


class Ticket(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "tickets"

    public_id: Mapped[str] = mapped_column(String(22), unique=True)
    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE")
    )
    service_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("services.id", ondelete="RESTRICT")
    )
    station_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("stations.id", ondelete="SET NULL"), default=None
    )
    service_date: Mapped[date] = mapped_column(Date)
    ticket_number: Mapped[int]
    display_code: Mapped[str] = mapped_column(String(8))
    client_name: Mapped[str] = mapped_column(String(60))
    client_token: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(
        String(16),
        default=TicketStatus.WAITING.value,
        server_default=TicketStatus.WAITING.value,
    )
    priority: Mapped[int] = mapped_column(SmallInteger, default=0, server_default=text("0"))
    requeue_count: Mapped[int] = mapped_column(
        SmallInteger, default=0, server_default=text("0")
    )
    called_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    estimated_wait_min: Mapped[int | None] = mapped_column(default=None)
    version: Mapped[int] = mapped_column(default=1, server_default=text("1"))

    __table_args__ = (
        CheckConstraint(f"status IN ({sql_in(TicketStatus)})", name="status"),
        CheckConstraint("requeue_count BETWEEN 0 AND 1", name="requeue_count"),
        CheckConstraint("called_at IS NULL OR called_at >= created_at", name="called_after_created"),
        CheckConstraint(
            "started_at IS NULL OR (called_at IS NOT NULL AND started_at >= called_at)",
            name="started_after_called",
        ),
        CheckConstraint(
            "finished_at IS NULL OR finished_at >= created_at", name="finished_after_created"
        ),
        # Número único por negocio, servicio y día
        UniqueConstraint(
            "business_id", "service_id", "service_date", "ticket_number",
            name="uq_tickets_daily_number",
        ),
        # Un cliente (dispositivo), un solo turno activo por negocio
        Index(
            "uq_tickets_one_active_per_client",
            "business_id", "client_token",
            unique=True,
            postgresql_where=text(f"status IN ({ACTIVE_SQL})"),
        ),
        # Un puesto atiende un solo turno a la vez
        Index(
            "uq_tickets_one_active_per_station",
            "station_id",
            unique=True,
            postgresql_where=text(f"status IN ({HOLDS_STATION_SQL})"),
        ),
        # Búsqueda del siguiente turno en espera
        Index(
            "ix_tickets_waiting_queue",
            "business_id", text("priority DESC"), "created_at",
            postgresql_where=text("status = 'waiting'"),
        ),
        Index("ix_tickets_business_date", "business_id", "service_date"),
    )