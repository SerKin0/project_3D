"""Схемы принтеров."""

from pydantic import BaseModel, ConfigDict, Field


class PrinterOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    owner_id: int | None = None
    owner_name: str
    build_x: int
    build_y: int
    build_z: int
    materials: list[str]
    hours_per_day: int
    is_active: bool
    notes: str


class PrinterCreateIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    owner_id: int | None = None
    owner_name: str = Field("", max_length=120)
    build_x: int = Field(220, ge=20, le=2000)
    build_y: int = Field(220, ge=20, le=2000)
    build_z: int = Field(250, ge=20, le=2000)
    materials: list[str] = Field(default_factory=lambda: ["PLA", "PETG"])
    hours_per_day: int = Field(8, ge=0, le=24)
    is_active: bool = True
    notes: str = Field("", max_length=2000)


class PrinterUpdateIn(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=120)
    owner_id: int | None = None
    owner_name: str | None = Field(None, max_length=120)
    build_x: int | None = Field(None, ge=20, le=2000)
    build_y: int | None = Field(None, ge=20, le=2000)
    build_z: int | None = Field(None, ge=20, le=2000)
    materials: list[str] | None = None
    hours_per_day: int | None = Field(None, ge=0, le=24)
    is_active: bool | None = None
    notes: str | None = Field(None, max_length=2000)
