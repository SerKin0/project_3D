"""Заявки на печать и история статусов."""

from datetime import date, datetime, timezone

from sqlalchemy import JSON, Date, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.modules.users.orm import User


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Order(Base):
    __tablename__ = "orders"

    STATUS_NEW = "new"
    STATUS_ACCEPTED = "accepted"
    STATUS_PRINTING = "printing"
    STATUS_DONE = "done"
    STATUS_REJECTED = "rejected"
    STATUS_CANCELLED = "cancelled"

    STATUSES = (STATUS_NEW, STATUS_ACCEPTED, STATUS_PRINTING, STATUS_DONE, STATUS_REJECTED, STATUS_CANCELLED)
    ACTIVE_STATUSES = (STATUS_NEW, STATUS_ACCEPTED, STATUS_PRINTING, STATUS_DONE)
    ADMIN_STATUSES = (STATUS_NEW, STATUS_ACCEPTED, STATUS_PRINTING, STATUS_DONE, STATUS_REJECTED)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    printer_id: Mapped[int | None] = mapped_column(ForeignKey("printers.id", ondelete="SET NULL"), nullable=True)

    title: Mapped[str] = mapped_column(String(255))
    comment: Mapped[str] = mapped_column(Text, default="")
    admin_note: Mapped[str] = mapped_column(Text, default="")

    material: Mapped[str] = mapped_column(String(20), default="PLA")
    color: Mapped[str] = mapped_column(String(20), default="black")
    # Сопоставление цветов 3MF с пластиком мастерской: [{file_id, hex, color}].
    color_map: Mapped[list] = mapped_column(JSON, default=list)
    # Выбранные детали 3MF: [{file_id, part_id, name, material, color, quantity}].
    part_map: Mapped[list] = mapped_column(JSON, default=list)
    quality: Mapped[str] = mapped_column(String(20), default="standard")
    infill_pct: Mapped[int] = mapped_column(Integer, default=15)
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    postprocessing: Mapped[list] = mapped_column(JSON, default=list)

    status: Mapped[str] = mapped_column(String(20), default=STATUS_NEW, index=True)
    billing: Mapped[str] = mapped_column(String(20), default="manual")  # spool | manual

    weight_g: Mapped[float | None] = mapped_column(Float, nullable=True)
    price_rub: Mapped[int] = mapped_column(Integer, default=0)
    print_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    deadline: Mapped[date | None] = mapped_column(Date, nullable=True)

    # Печать из катушки заказчика: материал не начисляется.
    spool_id: Mapped[int | None] = mapped_column(
        ForeignKey("spools.id", ondelete="SET NULL"), nullable=True
    )
    # Код причины, если печатник отказался от заявки.
    decline_reason: Mapped[str] = mapped_column(String(40), default="")

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, server_default=func.now()
    )

    user: Mapped[User] = relationship("User", lazy="selectin")
    files: Mapped[list["StoredFile"]] = relationship(
        "StoredFile", back_populates="order", lazy="selectin", cascade="all, delete-orphan"
    )
    events: Mapped[list["OrderEvent"]] = relationship(
        "OrderEvent", back_populates="order", lazy="selectin", order_by="OrderEvent.id"
    )
    printer: Mapped["Printer | None"] = relationship("Printer", lazy="selectin")
    spool: Mapped["Spool | None"] = relationship("Spool", lazy="selectin")

    @property
    def number(self) -> str:
        return f"3D-{self.id:04d}"

    @property
    def multicolor(self) -> bool:
        return isinstance(self.color_map, list) and len(self.color_map) > 1


class OrderEvent(Base):
    __tablename__ = "order_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(20))
    note: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now())

    order: Mapped[Order] = relationship("Order", back_populates="events")
    author: Mapped[User | None] = relationship("User", lazy="selectin")


from app.modules.files.orm import StoredFile  # noqa: E402,F401
from app.modules.printers.orm import Printer  # noqa: E402,F401
from app.modules.spools.orm import Spool  # noqa: E402,F401
