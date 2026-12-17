"""Серверные cookie-сессии.

В cookie лежит только случайный токен, в базе — его SHA-256. Сессию можно
отозвать (выход, смена пароля, блокировка пользователя), а срок жизни
проверяется на сервере при каждом запросе.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Request, Response
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.modules.auth.orm import AuthSession

COOKIE_NAME = "print3d_session"
_MAX_TOKEN_LENGTH = 256


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(value: datetime) -> datetime:
    """SQLite возвращает naive datetime — считаем его UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def client_ip(request: Request) -> str:
    # X-Forwarded-For намеренно не доверяем: его легко подделать, если перед
    # приложением нет доверенного прокси.
    return request.client.host if request.client else "unknown"


def _user_agent(request: Request) -> str | None:
    value = request.headers.get("user-agent")
    if not value:
        return None
    return value[:512]


async def create_session(db: AsyncSession, user_id: int, request: Request) -> str:
    """Создать новую сессию. Токен в открытом виде возвращается только здесь."""
    now = utcnow()
    await db.execute(delete(AuthSession).where(AuthSession.expires_at <= now))
    token = secrets.token_urlsafe(32)
    db.add(
        AuthSession(
            user_id=user_id,
            token_hash=hash_session_token(token),
            created_at=now,
            last_used_at=now,
            expires_at=now + timedelta(seconds=settings.session_max_age),
            ip_address=client_ip(request)[:64],
            user_agent=_user_agent(request),
        )
    )
    await db.commit()
    return token


async def resolve_session(db: AsyncSession, token: str | None) -> AuthSession | None:
    if not token or len(token) > _MAX_TOKEN_LENGTH:
        return None
    session = (
        await db.execute(
            select(AuthSession).where(AuthSession.token_hash == hash_session_token(token))
        )
    ).scalar_one_or_none()
    if session is None:
        return None

    now = utcnow()
    if as_utc(session.expires_at) <= now:
        await db.delete(session)
        await db.commit()
        return None

    if now - as_utc(session.last_used_at) >= timedelta(
        seconds=settings.session_last_used_update_seconds
    ):
        session.last_used_at = now
        await db.commit()
    return session


async def revoke_session(db: AsyncSession, token: str | None) -> None:
    if not token:
        return
    await db.execute(
        delete(AuthSession).where(AuthSession.token_hash == hash_session_token(token))
    )
    await db.commit()


async def revoke_user_sessions(
    db: AsyncSession, user_id: int, keep_token: str | None = None
) -> None:
    statement = delete(AuthSession).where(AuthSession.user_id == user_id)
    if keep_token:
        statement = statement.where(AuthSession.token_hash != hash_session_token(keep_token))
    await db.execute(statement)
    await db.commit()


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=settings.session_max_age,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(
        COOKIE_NAME,
        path="/",
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
    )


__all__ = [
    "COOKIE_NAME",
    "as_utc",
    "clear_session_cookie",
    "client_ip",
    "create_session",
    "hash_session_token",
    "resolve_session",
    "revoke_session",
    "revoke_user_sessions",
    "set_session_cookie",
    "utcnow",
]
