"""Загруженные файлы моделей."""

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class StoredFile(Base):
    __tablename__ = "files"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), nullable=True, index=True)

    orig_filename: Mapped[str] = mapped_column(String(255))
    stored_key: Mapped[str] = mapped_column(String(128), unique=True)
    # Ключ PNG-превью (скриншот модели из стартовой позиции).
    preview_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    ext: Mapped[str] = mapped_column(String(10))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64), default="")
    # Сколько копий этой модели печатать в заказе (задаётся при оформлении).
    quantity: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    # Материал и цвет модели (назначаются при оформлении заказа).
    material: Mapped[str | None] = mapped_column(String(20), default="PLA", nullable=True)
    color: Mapped[str | None] = mapped_column(String(20), default="black", nullable=True)
    # Точные настройки печати конкретной модели.
    quality: Mapped[str | None] = mapped_column(String(20), default="standard", nullable=True)
    infill_pct: Mapped[int | None] = mapped_column(Integer, default=15, nullable=True)
    postprocessing: Mapped[list | None] = mapped_column(JSON, default=list, nullable=True)
    # Число печатных плит (столов) в 3MF; у STL/OBJ всегда 1.
    plates: Mapped[int] = mapped_column(Integer, default=1, server_default="1")

    volume_mm3: Mapped[float | None] = mapped_column(Float, nullable=True)
    surface_mm2: Mapped[float | None] = mapped_column(Float, nullable=True)
    bbox: Mapped[list | None] = mapped_column(JSON, nullable=True)
    triangles: Mapped[int | None] = mapped_column(Integer, nullable=True)
    watertight: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    parse_error: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Палитра 3MF: hex, имя базового материала, доля объёма и площадь.
    colors: Mapped[list | None] = mapped_column(JSON, nullable=True)
    # Детали 3MF: id, имя, стол, объём, габариты, число треугольников.
    parts: Mapped[list | None] = mapped_column(JSON, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    order: Mapped["Order | None"] = relationship("Order", back_populates="files")

    @property
    def bbox_size(self) -> list[float] | None:
        return self.bbox if isinstance(self.bbox, list) else None

    @property
    def has_preview(self) -> bool:
        return bool(self.preview_key)

    @property
    def multicolor(self) -> bool:
        return isinstance(self.colors, list) and len(self.colors) > 1


# Импорт только для аннотации типа; SQLAlchemy разрешает строку "Order" сам.
from app.modules.orders.orm import Order  # noqa: E402,F401
