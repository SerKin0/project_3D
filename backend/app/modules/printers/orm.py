"""Парк принтеров: у каждого свои габариты, материалы и доступное время."""

from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, func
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
    manufacturer: Mapped[str] = mapped_column(String(120), default="")
    technology: Mapped[str] = mapped_column(String(40), default="FDM")
    multicolor: Mapped[bool] = mapped_column(Boolean, default=False)
    multicolor_system: Mapped[str] = mapped_column(String(120), default="")
    color_count: Mapped[int] = mapped_column(Integer, default=1)
    tool_changer: Mapped[bool] = mapped_column(Boolean, default=False)
    nozzle_count: Mapped[int] = mapped_column(Integer, default=1)
    build_x: Mapped[int] = mapped_column(Integer, default=220)
    build_y: Mapped[int] = mapped_column(Integer, default=220)
    build_z: Mapped[int] = mapped_column(Integer, default=250)
    max_nozzle_temp_c: Mapped[int | None] = mapped_column(Integer, nullable=True)
    enclosed: Mapped[bool] = mapped_column(Boolean, default=False)
    chamber_heater: Mapped[bool] = mapped_column(Boolean, default=False)
    materials: Mapped[list] = mapped_column(JSON, default=list)
    # Параметры расчёта стоимости часа работы принтера.
    power_w: Mapped[int] = mapped_column(Integer, default=200)
    electricity_price_per_kwh: Mapped[float] = mapped_column(Float, default=5.0)
    depreciation_per_hour: Mapped[float] = mapped_column(Float, default=10.0)
    maintenance_per_hour: Mapped[float] = mapped_column(Float, default=2.0)
    other_per_hour: Mapped[float] = mapped_column(Float, default=0.0)
    hours_per_day: Mapped[int] = mapped_column(Integer, default=8)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, server_default=func.now()
    )

    owner: Mapped[User | None] = relationship("User", lazy="selectin")

    @property
    def hour_cost_rub(self) -> float:
        electricity = (
            float(self.power_w or 0) / 1000.0
            * float(self.electricity_price_per_kwh or 0)
        )
        return round(
            electricity
            + float(self.depreciation_per_hour or 0)
            + float(self.maintenance_per_hour or 0)
            + float(self.other_per_hour or 0),
            2,
        )

    @property
    def build_volume(self) -> list[int]:
        return [self.build_x, self.build_y, self.build_z]

    @property
    def build_max_mm(self) -> int:
        return max(self.build_x, self.build_y, self.build_z)
