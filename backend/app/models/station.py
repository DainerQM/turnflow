import uuid

from sqlalchemy import CheckConstraint, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.constants import StationStatus
from app.models.base import Base, UUIDPrimaryKeyMixin, sql_in


class Station(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "stations"

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(60))
    status: Mapped[str] = mapped_column(String(16), default=StationStatus.AVAILABLE.value)
    operator_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )

    __table_args__ = (
        UniqueConstraint("business_id", "name", name="uq_stations_business_name"),
        CheckConstraint(f"status IN ({sql_in(StationStatus)})", name="status"),
    )