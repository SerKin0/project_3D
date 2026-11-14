"""Катушки пластика, которые заказчик передаёт мастерской."""

from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.modules.users.orm import User


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Spool(Base):
    """Катушка: либо обмен на кредиты, либо материал для своих заказов."""

    __tablename__ = "spools"

    MODE_CREDITS = "credits"
    MODE_PRINT = "print"
    MODES = (MODE_CREDITS, MODE_PRINT)

    STATUS_OFFERED = "offered"
    STATUS_ACCEPTED = "accepted"
    STATUS_DECLINED = "declined"
    STATUS_CANCELLED = "cancelled"
    STATUSES = (STATUS_OFFERED, STATUS_ACCEPTED, STATUS_DECLINED, STATUS_CANCELLED)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    material: Mapped[str] = mapped_column(String(20), index=True)
    weight_g: Mapped[int] = mapped_column(Integer, default=1000)
    remaining_g: Mapped[float] = mapped_column(Float, default=0.0)
    price_per_kg_rub: Mapped[float] = mapped_column(Float, default=1000.0)
    mode: Mapped[str] = mapped_column(String(20), default=MODE_CREDITS)
    status: Mapped[str] = mapped_column(String(20), default=STATUS_OFFERED, index=True)
    credits_issued: Mapped[int] = mapped_column(Integer, default=0)
    note: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now()
    )
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped[User] = relationship("User", foreign_keys=[user_id], lazy="selectin")

    @property
    def value_rub(self) -> float:
        return round(self.weight_g / 1000.0 * float(self.price_per_kg_rub), 2)

    @property
    def value_credits(self) -> int:
        from app.services.pricing import rub_to_credits

        return rub_to_credits(self.value_rub)
