"""Схемы ИИ-помощника."""

from typing import Any

from pydantic import BaseModel, Field


class SuggestIn(BaseModel):
    message: str = Field(..., min_length=2, max_length=3000)
    files: list[str] = Field(default_factory=list, max_length=30)


class SuggestOut(BaseModel):
    source: str
    fields: dict[str, Any]
    notes: list[str] = Field(default_factory=list)
