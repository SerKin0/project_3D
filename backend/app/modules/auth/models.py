"""Схемы авторизации."""

from typing import Literal

from pydantic import BaseModel

DemoRole = Literal["student", "staff", "modeler", "printer", "admin"]


class DemoLoginIn(BaseModel):
    role: DemoRole = "student"


class AuthConfigOut(BaseModel):
    app_name: str
    demo_mode: bool
    google_enabled: bool
    telegram_bot_username: str | None = None
    welcome_credits: int
    staff_welcome_credits: int
    credit_rub_rate: float
    public_url: str


class TelegramLoginIn(BaseModel):
    id: int
    first_name: str | None = None
    last_name: str | None = None
    username: str | None = None
    photo_url: str | None = None
    auth_date: int
    hash: str
