"""Схемы принтеров."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

PrinterTechnology = Literal[
    "FDM", "FFF", "SLA", "DLP", "LCD", "SLS", "SLM", "MJF", "PolyJet", "LOM"
]


class PrinterOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    owner_id: int | None = None
    owner_name: str
    manufacturer: str = ""
    technology: str = "FDM"
    multicolor: bool = False
    multicolor_system: str = ""
    color_count: int = 1
    tool_changer: bool = False
    nozzle_count: int = 1
    build_x: int
    build_y: int
    build_z: int
    max_nozzle_temp_c: int | None = None
    enclosed: bool = False
    chamber_heater: bool = False
    materials: list[str]
    power_w: int = 200
    electricity_price_per_kwh: float = 5.0
    depreciation_per_hour: float = 10.0
    maintenance_per_hour: float = 2.0
    other_per_hour: float = 0.0
    hour_cost_rub: float = 0.0
    hours_per_day: int
    is_active: bool
    notes: str


class PrinterCreateIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    owner_id: int | None = None
    owner_name: str = Field("", max_length=120)
    manufacturer: str = Field("", max_length=120)
    technology: PrinterTechnology = "FDM"
    multicolor: bool = False
    multicolor_system: str = Field("", max_length=120)
    color_count: int = Field(1, ge=1, le=64)
    tool_changer: bool = False
    nozzle_count: int = Field(1, ge=1, le=16)
    build_x: int = Field(220, ge=20, le=2000)
    build_y: int = Field(220, ge=20, le=2000)
    build_z: int = Field(250, ge=20, le=2000)
    max_nozzle_temp_c: int | None = Field(None, ge=0, le=500)
    enclosed: bool = False
    chamber_heater: bool = False
    materials: list[str] = Field(default_factory=list)
    power_w: int = Field(200, ge=0, le=5000)
    electricity_price_per_kwh: float = Field(5.0, ge=0, le=100)
    depreciation_per_hour: float = Field(10.0, ge=0, le=10000)
    maintenance_per_hour: float = Field(2.0, ge=0, le=10000)
    other_per_hour: float = Field(0.0, ge=0, le=10000)
    hours_per_day: int = Field(8, ge=0, le=24)
    is_active: bool = True
    notes: str = Field("", max_length=2000)


class PrinterUpdateIn(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=120)
    owner_id: int | None = None
    owner_name: str | None = Field(None, max_length=120)
    manufacturer: str | None = Field(None, max_length=120)
    technology: PrinterTechnology | None = None
    multicolor: bool | None = None
    multicolor_system: str | None = Field(None, max_length=120)
    color_count: int | None = Field(None, ge=1, le=64)
    tool_changer: bool | None = None
    nozzle_count: int | None = Field(None, ge=1, le=16)
    build_x: int | None = Field(None, ge=20, le=2000)
    build_y: int | None = Field(None, ge=20, le=2000)
    build_z: int | None = Field(None, ge=20, le=2000)
    max_nozzle_temp_c: int | None = Field(None, ge=0, le=500)
    enclosed: bool | None = None
    chamber_heater: bool | None = None
    materials: list[str] | None = None
    power_w: int | None = Field(None, ge=0, le=5000)
    electricity_price_per_kwh: float | None = Field(None, ge=0, le=100)
    depreciation_per_hour: float | None = Field(None, ge=0, le=10000)
    maintenance_per_hour: float | None = Field(None, ge=0, le=10000)
    other_per_hour: float | None = Field(None, ge=0, le=10000)
    hours_per_day: int | None = Field(None, ge=0, le=24)
    is_active: bool | None = None
    notes: str | None = Field(None, max_length=2000)
