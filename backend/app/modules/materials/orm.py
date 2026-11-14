"""Остатки материалов и профили филамента."""

from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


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


class PrinterMaterial(Base):
    """Наличие конкретного типа и цвета у печатника.

    Одна строка — один доступный цвет. Дубликаты запрещены: повторное
    добавление того же цвета идемпотентно. Палитра для заказчика собирается
    как объединение библиотек всех активных печатников.
    """

    __tablename__ = "printer_materials"
    __table_args__ = (
        UniqueConstraint(
            "owner_id",
            "material",
            "color_code",
            name="uq_printer_material_owner_type_color",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    material: Mapped[str] = mapped_column(String(20), index=True)
    color_code: Mapped[str] = mapped_column(String(24), index=True)
    color_label: Mapped[str] = mapped_column(String(60), default="")
    color_hex: Mapped[str] = mapped_column(String(7), default="#8b929e")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, server_default=func.now()
    )
