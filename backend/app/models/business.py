from sqlalchemy import BigInteger, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin


class Business(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "businesses"

    code: Mapped[str] = mapped_column(String(8), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    slug: Mapped[str] = mapped_column(String(120), unique=True)
    timezone: Mapped[str] = mapped_column(
        String(50), default="America/Bogota", server_default="America/Bogota"
    )
    is_open: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    accepts_tickets: Mapped[bool] = mapped_column(default=True, server_default=text("true"))
    queue_version: Mapped[int] = mapped_column(BigInteger, default=0, server_default=text("0"))