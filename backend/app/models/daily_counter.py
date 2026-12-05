import uuid
from datetime import date

from sqlalchemy import CheckConstraint, Date, ForeignKey, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class DailyCounter(Base):
    """Último número de turno entregado por negocio, servicio y día."""

    __tablename__ = "daily_counters"

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), primary_key=True
    )
    service_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("services.id", ondelete="CASCADE"), primary_key=True
    )
    service_date: Mapped[date] = mapped_column(Date, primary_key=True)
    last_number: Mapped[int] = mapped_column(default=0, server_default=text("0"))

    __table_args__ = (CheckConstraint("last_number >= 0", name="last_number_non_negative"),)