"""Pydantic-схемы каталога материалов и библиотеки печатника."""

from datetime import datetime

from pydantic import BaseModel, Field


class MaterialOut(BaseModel):
    code: str
    label: str
    group: str = "other"
    group_label: str = "Прочее"
    grade: str = ""
    density: float
    price_per_kg_rub: float
    throughput_g_h: float
    description: str
    vendor: str
    stock_g: int
    in_stock: bool
    stock_status: str
    nozzle_temp_c: int | None = None
    bed_temp_c: int | None = None
    chamber_required: bool = False
    drying: str = ""
    notes: str = ""
    speed_range: str = ""
    shrinkage: str = ""
    strength_pct: int = 0


class ColorOut(BaseModel):
    code: str
    label: str
    hex: str


class PaletteColorOut(ColorOut):
    """Цвет в общей палитре мастерской и число печатников с ним."""

    printers: int = 1


class PrinterMaterialIn(BaseModel):
    material: str = Field(..., min_length=1, max_length=20)
    color_code: str = Field(..., min_length=1, max_length=24)


class PrinterMaterialOut(BaseModel):
    id: int
    material: str
    material_label: str
    color_code: str
    color_label: str
    color_hex: str
    created_at: datetime
    updated_at: datetime


class PrinterLibraryOut(BaseModel):
    items: list[PrinterMaterialOut]


class QualityOut(BaseModel):
    code: str
    label: str
    layer_mm: float
    price_mult: float
    time_mult: float
    description: str


class PostprocessingOut(BaseModel):
    code: str
    label: str
    price_rub: int
    description: str


class MaterialsCatalogOut(BaseModel):
    materials: list[MaterialOut]
    colors: list[ColorOut]
    palettes: dict[str, list[PaletteColorOut]] = Field(default_factory=dict)
    qualities: list[QualityOut]
    postprocessing: list[PostprocessingOut]
    credit_rub_rate: float
    machine_hour_rub: float
    min_price_rub: float


class MaterialUpdateIn(BaseModel):
    vendor: str | None = Field(None, max_length=120)
    stock_g: int | None = Field(None, ge=0, le=1_000_000)
    price_per_kg_rub: float | None = Field(None, ge=1, le=1_000_000)
    nozzle_temp_c: int | None = Field(None, ge=0, le=500)
    bed_temp_c: int | None = Field(None, ge=0, le=300)
    chamber_required: bool | None = None
    drying: str | None = Field(None, max_length=160)
    notes: str | None = Field(None, max_length=2000)


class StockAdjustIn(BaseModel):
    delta_g: int = Field(..., ge=-1_000_000, le=1_000_000)
    reason: str = Field("", max_length=250)
