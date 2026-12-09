"""Схемы авторизации."""

import re
from typing import Literal

from pydantic import BaseModel, field_validator

DemoRole = Literal["student", "staff", "modeler", "printer", "admin"]

# Локальная часть и домен из меток через точку: отсекает «student» и
# «student@mail», не претендуя на полный RFC 5322.
EMAIL_RE = re.compile(
    r"^(?!\.)(?!.*\.\.)"
    r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]{0,63}[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]"
    r"@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*"
    r"\.[A-Za-z]{2,63}$"
)


class DemoLoginIn(BaseModel):
    role: DemoRole = "student"


class LoginIn(BaseModel):
    email: str
    password: str

    @field_validator("email")
    @classmethod
    def _valid_email(cls, value: str) -> str:
        email = value.strip().lower()
        if len(email) > 320 or not EMAIL_RE.fullmatch(email):
            raise ValueError("Укажите корректный адрес почты, например student@example.com")
        return email

    @field_validator("password")
    @classmethod
    def _non_empty_password(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Введите пароль")
        return value


class AuthConfigOut(BaseModel):
    app_name: str
    demo_mode: bool
    google_enabled: bool
    telegram_bot_username: str | None = None
    public_url: str


class TelegramLoginIn(BaseModel):
    id: int
    first_name: str | None = None
    last_name: str | None = None
    username: str | None = None
    photo_url: str | None = None
    auth_date: int
    hash: str
