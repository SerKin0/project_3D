"""Остатки материалов и профили филамента."""

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class MaterialStock(Base):
    """Складская карточка материала.

    Физические свойства (плотность, пропускная способность) живут в
    ``app.services.pricing.MATERIALS``; здесь — то, что меняется: остаток,
    производитель, цена за килограмм и параметры профиля.
    """

    __tablename__ = "material_stock"

    code: Mapped[str] = mapped_column(String(20), primary_key=True)
    vendor: Mapped[str] = mapped_column(String(120), default="")
    stock_g: Mapped[int] = mapped_column(Integer, default=0)
    price_per_kg_rub: Mapped[float] = mapped_column(Float, default=1000.0)
    nozzle_temp_c: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bed_temp_c: Mapped[int | None] = mapped_column(Integer, nullable=True)
    chamber_required: Mapped[bool] = mapped_column(Boolean, default=False)
    drying: Mapped[str] = mapped_column(String(160), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, server_default=func.now()
    )
