"""Схемы заявок и расчёта стоимости."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.files.models import FileOut
from app.modules.printers.models import PrinterOut
from app.modules.users.models import QuotaOut, UserShort

OrderStatus = Literal["new", "accepted", "printing", "done", "rejected", "cancelled"]
Billing = Literal["quota", "credits", "manual"]


class OrderDraftIn(BaseModel):
    file_ids: list[int] = Field(default_factory=list, max_length=30)
    material: str = Field("PLA", max_length=20)
    color: str = Field("black", max_length=20)
    quality: str = Field("standard", max_length=20)
    infill_pct: int = Field(15, ge=5, le=100)
    quantity: int = Field(1, ge=1, le=50)
    postprocessing: list[str] = Field(default_factory=list, max_length=10)
    printer_id: int | None = None


class QuoteIn(OrderDraftIn):
    pass


class BreakdownItemOut(BaseModel):
    label: str
    credits: float


class QuoteOut(BaseModel):
    weight_g: float | None = None
    price_credits: int = 0
    print_minutes: int | None = None
    billing: Billing = "manual"
    amount_due_credits: int = 0
    balance_credits: int = 0
    quota: QuotaOut | None = None
    warnings: list[str] = Field(default_factory=list)
    breakdown: list[BreakdownItemOut] = Field(default_factory=list)
    files_count: int = 0
    can_place: bool = False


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
    charged: bool
    weight_g: float | None = None
    price_credits: int
    print_minutes: int | None = None
    deadline: date | None = None
    created_at: datetime
    updated_at: datetime
    user: UserShort
    files: list[FileOut] = Field(default_factory=list)


class OrderDetailOut(OrderOut):
    comment: str
    admin_note: str
    printer: PrinterOut | None = None
    events: list[OrderEventOut] = Field(default_factory=list)


class AdminOrderUpdateIn(BaseModel):
    status: OrderStatus | None = None
    admin_note: str | None = Field(None, max_length=2000)
    printer_id: int | None = None
    price_credits: int | None = Field(None, ge=0, le=100000)


class OrderStatsOut(BaseModel):
    total: int
    new: int
    in_progress: int
    done: int
    rejected: int
    users: int
    done_grams_month: float
    credits_balance_total: int
