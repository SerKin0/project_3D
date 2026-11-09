"""Схемы авторизации."""

from typing import Literal

from pydantic import BaseModel


class DemoLoginIn(BaseModel):
    role: Literal["student", "staff", "admin"] = "student"


class AuthConfigOut(BaseModel):
    app_name: str
    demo_mode: bool
    google_enabled: bool
    telegram_bot_username: str | None = None
    assistant_enabled: bool
    welcome_credits: int
    staff_monthly_quota_g: int
    public_url: str


class TelegramLoginIn(BaseModel):
    id: int
    first_name: str | None = None
    last_name: str | None = None
    username: str | None = None
    photo_url: str | None = None
    auth_date: int
    hash: str
