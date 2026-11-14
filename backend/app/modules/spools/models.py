"""Pydantic-схемы катушек."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.users.models import UserShort


class SpoolCreateIn(BaseModel):
    material: str = Field(..., max_length=20)
    weight_g: int = Field(1000, ge=50, le=50000)
    price_per_kg_rub: float | None = Field(None, ge=1, le=1_000_000)
    mode: Literal["credits", "print"] = "credits"
    note: str = Field("", max_length=500)


class SpoolOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user: UserShort
    material: str
    weight_g: int
    remaining_g: float
    price_per_kg_rub: float
    value_rub: float
    value_credits: int
    mode: str
    status: str
    credits_issued: int
    note: str
    created_at: datetime
    accepted_at: datetime | None = None


class SpoolDeclineIn(BaseModel):
    reason: str = Field("", max_length=300)
