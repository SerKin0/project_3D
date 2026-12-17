"""Схемы загруженных файлов."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class FileColorOut(BaseModel):
    hex: str
    name: str = ""
    share: float = 0
    triangles: int = 0
    area_mm2: float = 0
    volume_mm3: float | None = None


class FilePartOut(BaseModel):
    id: str
    name: str
    plate: int | None = None
    volume_mm3: float = 0
    bbox: list[float] | None = None
    triangles: int = 0
    index: int = 0
    color: str | None = None


class FileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    orig_filename: str
    ext: str
    size_bytes: int
    quantity: int = 1
    material: str | None = None
    color: str | None = None
    quality: str = "standard"
    infill_pct: int = 15
    postprocessing: list[str] = Field(default_factory=list)
    plates: int = 1
    volume_mm3: float | None = None
    surface_mm2: float | None = None
    bbox: list[float] | None = None
    triangles: int | None = None
    watertight: bool | None = None
    parse_error: str | None = None
    has_preview: bool = False
    colors: list[FileColorOut] = Field(default_factory=list)
    multicolor: bool = False
    parts: list[FilePartOut] = Field(default_factory=list)
    created_at: datetime

    @field_validator("colors", mode="before")
    @classmethod
    def _no_colors_as_empty(cls, value):
        return value if isinstance(value, list) else []

    @field_validator("parts", mode="before")
    @classmethod
    def _no_parts_as_empty(cls, value):
        return value if isinstance(value, list) else []

    @field_validator("quality", mode="before")
    @classmethod
    def _quality_or_default(cls, value):
        return value or "standard"

    @field_validator("infill_pct", mode="before")
    @classmethod
    def _infill_or_default(cls, value):
        return value if value is not None else 15

    @field_validator("postprocessing", mode="before")
    @classmethod
    def _postprocessing_as_list(cls, value):
        return value if isinstance(value, list) else []


class FileListOut(BaseModel):
    items: list[FileOut]
