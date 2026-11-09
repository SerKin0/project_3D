"""Pydantic-схемы админки."""

from pydantic import BaseModel, Field

from app.modules.orders.models import OrderOut
from app.modules.users.models import AdminUserOut, RoleName


class AdminStatsOut(BaseModel):
    total: int
    new: int
    in_progress: int
    done: int
    rejected: int
    users: int
    done_grams_month: float
    credits_balance_total: int
    recent: list[OrderOut] = Field(default_factory=list)


class AdminOrdersOut(BaseModel):
    items: list[OrderOut]


class AdminUsersOut(BaseModel):
    items: list[AdminUserOut]


class AdminUserUpdateIn(BaseModel):
    role: RoleName | None = None
    is_active: bool | None = None


class CreditsResultOut(BaseModel):
    user_id: int
    balance_credits: int


class QuotaChangeResultOut(BaseModel):
    user_id: int
    remaining: float | None = None
