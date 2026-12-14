"""Парк принтеров: у каждого свои габариты, материалы и доступное время."""

from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.modules.users.orm import User


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Printer(Base):
    __tablename__ = "printers"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    owner_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    owner_name: Mapped[str] = mapped_column(String(120), default="")
    build_x: Mapped[int] = mapped_column(Integer, default=220)
    build_y: Mapped[int] = mapped_column(Integer, default=220)
    build_z: Mapped[int] = mapped_column(Integer, default=250)
    materials: Mapped[list] = mapped_column(JSON, default=list)
    hours_per_day: Mapped[int] = mapped_column(Integer, default=8)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, server_default=func.now()
    )

    owner: Mapped[User | None] = relationship("User", lazy="selectin")

    @property
    def build_volume(self) -> list[int]:
        return [self.build_x, self.build_y, self.build_z]

    @property
    def build_max_mm(self) -> int:
        return max(self.build_x, self.build_y, self.build_z)
