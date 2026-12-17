"""Ограничение попыток входа и регистрации (БД, а не память процесса)."""

from __future__ import annotations

from datetime import timedelta

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.modules.auth.orm import LoginThrottle
from app.security.session import as_utc, client_ip, utcnow


def _email_key(email: str) -> str:
    return f"email:{email.lower().strip()}"


def _ip_key(request: Request, scope: str = "login") -> str:
    return f"{scope}:ip:{client_ip(request)}"


def _locked_seconds(row: LoginThrottle | None, now) -> int:
    if row is None or row.locked_until is None:
        return 0
    remaining = (as_utc(row.locked_until) - now).total_seconds()
    return max(0, int(remaining))


def _threshold(key: str) -> int:
    if key.startswith("email:"):
        return settings.login_max_attempts
    if key.startswith("register:"):
        return settings.registration_max_attempts
    return settings.login_ip_max_attempts


def _window_seconds(key: str) -> int:
    if key.startswith("register:"):
        return settings.registration_window_seconds
    return settings.login_attempt_window_seconds


def _lockout_seconds(key: str) -> int:
    if key.startswith("register:"):
        return settings.registration_window_seconds
    return settings.login_lockout_seconds


async def _check_rows(db: AsyncSession, keys: list[str], now) -> int:
    longest = 0
    for key in keys:
        row = await db.get(LoginThrottle, key)
        longest = max(longest, _locked_seconds(row, now))
    return longest


async def login_locked_seconds(db: AsyncSession, request: Request, email: str) -> int:
    now = utcnow()
    return await _check_rows(db, [_email_key(email), _ip_key(request)], now)


async def register_locked_seconds(db: AsyncSession, request: Request) -> int:
    now = utcnow()
    return await _check_rows(db, [_ip_key(request, "register")], now)


async def _record_failures(db: AsyncSession, keys: list[str]) -> None:
    now = utcnow()
    for key in keys:
        row = await db.get(LoginThrottle, key)
        if row is None:
            row = LoginThrottle(
                key=key,
                failures=0,
                window_started_at=now,
                updated_at=now,
            )
            db.add(row)
        window_started = as_utc(row.window_started_at)
        if (now - window_started).total_seconds() >= _window_seconds(key):
            row.window_started_at = now
            row.failures = 0
            row.locked_until = None
        row.failures = (row.failures or 0) + 1
        if row.failures >= _threshold(key):
            row.locked_until = now + timedelta(seconds=_lockout_seconds(key))
        row.updated_at = now
    await db.commit()


async def record_login_failure(db: AsyncSession, request: Request, email: str) -> None:
    await _record_failures(db, [_email_key(email), _ip_key(request)])


async def record_register_failure(db: AsyncSession, request: Request) -> None:
    await _record_failures(db, [_ip_key(request, "register")])


async def reset_login_failures(db: AsyncSession, email: str) -> None:
    row = await db.get(LoginThrottle, _email_key(email))
    if row is not None:
        await db.delete(row)
        await db.commit()


__all__ = [
    "login_locked_seconds",
    "record_login_failure",
    "record_register_failure",
    "register_locked_seconds",
    "reset_login_failures",
]
