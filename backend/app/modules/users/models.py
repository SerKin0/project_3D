"""Pydantic-схемы пользователей, ролей и моделистов."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

RoleName = Literal["student", "staff", "modeler", "printer", "admin"]


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str | None = None
    full_name: str
    avatar_url: str | None = None
    role: str
    roles: list[str] = Field(default_factory=list)
    telegram_username: str | None = None
    contact_email: str | None = None
    contact_telegram: str | None = None
    modeler_bio: str = ""
    modeler_specialties: list[str] = Field(default_factory=list)
    portfolio_url: str | None = None
    is_active: bool
    created_at: datetime


class UserShort(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    email: str | None = None
    avatar_url: str | None = None
    role: str
    roles: list[str] = Field(default_factory=list)


class UserStatsOut(BaseModel):
    orders_total: int
    orders_active: int


class MeOut(BaseModel):
    user: UserOut
    balance_credits: int
    balance_rub: float
    credit_rub_rate: float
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
    contact_email: str | None = Field(None, max_length=320)
    contact_telegram: str | None = Field(None, max_length=64)
    modeler_bio: str | None = Field(None, max_length=1200)
    modeler_specialties: list[str] | None = Field(None, max_length=8)
    portfolio_url: str | None = Field(None, max_length=512)


class GrantCreditsIn(BaseModel):
    delta: int = Field(..., ge=-100000, le=100000)
    reason: str = Field("", max_length=250)


class RoleUpdateIn(BaseModel):
    roles: list[RoleName] = Field(default_factory=list)


class ActiveUpdateIn(BaseModel):
    is_active: bool


class AdminUserOut(BaseModel):
    user: UserOut
    balance_credits: int
    orders_count: int


class AdminUsersOut(BaseModel):
    items: list[AdminUserOut]


class ModelerOut(BaseModel):
    id: int
    full_name: str
    avatar_url: str | None = None
    telegram: str | None = None
    email: str | None = None
    bio: str = ""
    specialties: list[str] = Field(default_factory=list)
    portfolio_url: str | None = None
