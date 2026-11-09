"""Pydantic-схемы пользователей."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

RoleName = Literal["student", "staff", "admin"]


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str | None = None
    full_name: str
    avatar_url: str | None = None
    role: str
    is_active: bool
    created_at: datetime


class UserShort(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    email: str | None = None
    avatar_url: str | None = None
    role: str


class QuotaOut(BaseModel):
    total: int
    used: float
    remaining: float
    resets_at: datetime


class UserStatsOut(BaseModel):
    orders_total: int
    orders_active: int


class MeOut(BaseModel):
    user: UserOut
    balance_credits: int
    quota: QuotaOut | None = None
    stats: UserStatsOut


class TransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    delta: int
    reason: str
    order_id: int | None = None
    created_at: datetime


class ProfileUpdateIn(BaseModel):
    full_name: str = Field("", max_length=120)


class GrantCreditsIn(BaseModel):
    delta: int = Field(..., ge=-100000, le=100000)
    reason: str = Field("", max_length=250)


class QuotaAdjustIn(BaseModel):
    delta_g: int = Field(..., ge=-100000, le=100000)
    reason: str = Field("", max_length=250)


class RoleUpdateIn(BaseModel):
    role: RoleName


class ActiveUpdateIn(BaseModel):
    is_active: bool


class AdminUserOut(BaseModel):
    user: UserOut
    balance_credits: int
    orders_count: int
    quota: QuotaOut | None = None


class AdminUsersOut(BaseModel):
    items: list[AdminUserOut]
