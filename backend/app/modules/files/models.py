"""Схемы загруженных файлов."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class FileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    orig_filename: str
    ext: str
    size_bytes: int
    quantity: int = 1
    volume_mm3: float | None = None
    surface_mm2: float | None = None
    bbox: list[float] | None = None
    triangles: int | None = None
    watertight: bool | None = None
    parse_error: str | None = None
    created_at: datetime


class FileListOut(BaseModel):
    items: list[FileOut]
