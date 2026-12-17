"""Схемы заявок и расчёта стоимости."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.files.models import FileOut
from app.modules.printers.models import PrinterOut
from app.modules.spools.models import SpoolOut
from app.modules.users.models import UserShort

OrderStatus = Literal["new", "accepted", "printing", "done", "rejected", "cancelled"]
Billing = Literal["spool", "manual"]


class ColorMapIn(BaseModel):
    file_id: int
    hex: str = Field(..., min_length=4, max_length=9)
    color: str = Field(..., max_length=20)


class ColorMapOut(BaseModel):
    file_id: int
    hex: str
    color: str


class FileMaterialIn(BaseModel):
    file_id: int
    material: str = Field("PLA", max_length=20)
    color: str = Field("black", max_length=20)


class FilePartIn(BaseModel):
    file_id: int
    part_id: str = Field(..., max_length=64)
    material: str = Field("PLA", max_length=20)
    color: str = Field("black", max_length=20)
    quantity: int = Field(1, ge=1, le=50)
    enabled: bool = True


class FilePartOut(BaseModel):
    file_id: int
    part_id: str
    name: str = ""
    material: str = "PLA"
    color: str = "black"
    quantity: int = 1


class FileSettingsIn(BaseModel):
    file_id: int
    quality: str = Field("standard", max_length=20)
    infill_pct: int = Field(15, ge=5, le=100)
    postprocessing: list[str] = Field(default_factory=list, max_length=10)


class FileSettingsOut(BaseModel):
    file_id: int
    quality: str
    infill_pct: int
    postprocessing: list[str] = Field(default_factory=list)


class FileQuoteOut(BaseModel):
    file_id: int
    name: str
    material: str
    color: str
    quality: str = "standard"
    infill_pct: int = 15
    postprocessing: list[str] = Field(default_factory=list)
    quantity: int = 1
    weight_g: float | None = None
    price_rub: int = 0


class OrderDraftIn(BaseModel):
    file_ids: list[int] = Field(default_factory=list, max_length=30)
    material: str = Field("PLA", max_length=20)
    color: str = Field("black", max_length=20)
    quality: str = Field("standard", max_length=20)
    infill_pct: int = Field(15, ge=5, le=100)
    quantity: int = Field(1, ge=1, le=50)
    # Количество копий для каждого файла (параллельно file_ids).
    # Если не задано, используется общее quantity для всех моделей.
    quantities: list[int] = Field(default_factory=list, max_length=30)
    postprocessing: list[str] = Field(default_factory=list, max_length=10)
    printer_id: int | None = None
    spool_id: int | None = None
    # Цвета многоцветного 3MF, уже сопоставленные с пластиком мастерской.
    color_map: list[ColorMapIn] = Field(default_factory=list, max_length=64)
    # Материал и цвет каждой модели (по file_id).
    file_materials: list[FileMaterialIn] = Field(default_factory=list, max_length=30)
    # Точные настройки каждой модели (по file_id).
    file_settings: list[FileSettingsIn] = Field(default_factory=list, max_length=30)
    # Выбранные детали 3MF: позволяют исключить часть файла из заказа.
    file_parts: list[FilePartIn] = Field(default_factory=list, max_length=200)


class QuoteIn(OrderDraftIn):
    pass


class BreakdownItemOut(BaseModel):
    label: str
    rub: float = 0


class PrinterFitOut(BaseModel):
    id: int
    fits: bool
    material_ok: bool
    reasons: list[str] = Field(default_factory=list)


class QuoteOut(BaseModel):
    weight_g: float | None = None
    price_rub: int = 0
    material_rub: float = 0
    machine_rub: float = 0
    postprocessing_rub: float = 0
    print_minutes: int | None = None
    billing: Billing = "manual"
    own_material: bool = False
    spool_id: int | None = None
    warnings: list[str] = Field(default_factory=list)
    breakdown: list[BreakdownItemOut] = Field(default_factory=list)
    printer_fits: list[PrinterFitOut] = Field(default_factory=list)
    files_count: int = 0
    can_place: bool = False
    color_map: list[ColorMapOut] = Field(default_factory=list)
    multicolor: bool = False
    part_map: list[FilePartOut] = Field(default_factory=list)
    file_costs: list[FileQuoteOut] = Field(default_factory=list)
    file_settings: list[FileSettingsOut] = Field(default_factory=list)


class OrderCreateIn(OrderDraftIn):
    title: str = Field("", max_length=255)
    comment: str = Field("", max_length=4000)
    deadline: date | None = None
    quick: bool = False


class OrderEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: str
    note: str
    created_at: datetime
    author: UserShort | None = None


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    number: str
    title: str
    status: str
    material: str
    color: str
    quality: str
    infill_pct: int
    quantity: int
    postprocessing: list[str]
    billing: str
    weight_g: float | None = None
    price_rub: int
    print_minutes: int | None = None
    deadline: date | None = None
    spool_id: int | None = None
    decline_reason: str = ""
    color_map: list[ColorMapOut] = Field(default_factory=list)
    multicolor: bool = False
    part_map: list[FilePartOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
    user: UserShort
    files: list[FileOut] = Field(default_factory=list)

    @field_validator("color_map", mode="before")
    @classmethod
    def _no_colors_as_empty(cls, value):
        return value if isinstance(value, list) else []

    @field_validator("part_map", mode="before")
    @classmethod
    def _no_parts_as_empty(cls, value):
        return value if isinstance(value, list) else []


class OrderDetailOut(OrderOut):
    comment: str
    admin_note: str
    printer: PrinterOut | None = None
    spool: SpoolOut | None = None
    events: list[OrderEventOut] = Field(default_factory=list)


class AdminOrderUpdateIn(BaseModel):
    status: OrderStatus | None = None
    admin_note: str | None = Field(None, max_length=2000)
    printer_id: int | None = None
    price_rub: int | None = Field(None, ge=0, le=100000)


class OrderStatsOut(BaseModel):
    total: int
    new: int
    in_progress: int
    done: int
    rejected: int
    users: int
    done_grams_month: float
