"""Схемы авторизации."""

import re

from pydantic import BaseModel, Field, field_validator, model_validator

from app.security.passwords import PASSWORD_MIN_LENGTH, validate_password

# Локальная часть и домен из меток через точку: отсекает «student» и
# «student@mail», не претендуя на полный RFC 5322.
EMAIL_RE = re.compile(
    r"^(?!\.)(?!.*\.\.)"
    r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]{0,63}[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]"
    r"@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*"
    r"\.[A-Za-z]{2,63}$"
)


def normalize_email(value: str) -> str:
    email = value.strip().lower()
    if len(email) > 320 or not EMAIL_RE.fullmatch(email):
        raise ValueError("Укажите корректный адрес почты, например student@example.com")
    return email


class LoginIn(BaseModel):
    email: str
    password: str

    @field_validator("email")
    @classmethod
    def _valid_email(cls, value: str) -> str:
        return normalize_email(value)

    @field_validator("password")
    @classmethod
    def _non_empty_password(cls, value: str) -> str:
        if not value:
            raise ValueError("Введите пароль")
        if len(value) > 256:
            raise ValueError("Слишком длинный пароль")
        return value


class RegisterIn(BaseModel):
    email: str
    password: str = Field(max_length=1024)
    full_name: str = Field("", max_length=120)

    @field_validator("email")
    @classmethod
    def _valid_email(cls, value: str) -> str:
        return normalize_email(value)

    @field_validator("full_name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        return " ".join(value.split())

    @model_validator(mode="after")
    def _valid_password(self) -> "RegisterIn":
        validate_password(self.password, self.email)
        return self


class PasswordChangeIn(BaseModel):
    current_password: str = Field("", max_length=256)
    new_password: str = Field(max_length=256)


class AuthConfigOut(BaseModel):
    app_name: str
    registration_enabled: bool
    password_min_length: int = PASSWORD_MIN_LENGTH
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
