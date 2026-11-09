"""Схемы импорта по ссылке."""

from pydantic import BaseModel, Field


class ExtractIn(BaseModel):
    url: str = Field(..., min_length=5, max_length=2000)


class CatalogFileOut(BaseModel):
    name: str
    url: str
    ext: str


class ExtractOut(BaseModel):
    site: str
    url: str
    title: str
    description: str
    image: str
    files: list[CatalogFileOut] = Field(default_factory=list)
    note: str = ""


class ImportIn(BaseModel):
    url: str = Field(..., min_length=5, max_length=2000)
    file_url: str | None = Field(None, max_length=2000)
    filename: str | None = Field(None, max_length=255)
