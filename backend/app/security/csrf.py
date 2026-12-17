"""CSRF-защита: подписанный double-submit cookie + заголовок X-CSRF-Token."""

from __future__ import annotations

import hmac
import secrets
from hashlib import sha256

from fastapi import Request, Response

from app.config import settings

COOKIE_NAME = "print3d_csrf"
HEADER_NAME = "X-CSRF-Token"
_MAX_TOKEN_LENGTH = 256


def _signature(nonce: str) -> str:
    return hmac.new(
        settings.secret_key.encode("utf-8"), nonce.encode("utf-8"), sha256
    ).hexdigest()


def generate_token() -> str:
    nonce = secrets.token_urlsafe(32)
    return f"{nonce}.{_signature(nonce)}"


def is_valid_token(token: str | None) -> bool:
    if not token or len(token) > _MAX_TOKEN_LENGTH:
        return False
    nonce, separator, signature = token.partition(".")
    if not separator or not nonce:
        return False
    return hmac.compare_digest(signature, _signature(nonce))


def current_token(request: Request) -> str | None:
    token = request.cookies.get(COOKIE_NAME)
    return token if is_valid_token(token) else None


def request_matches(request: Request) -> bool:
    cookie_token = current_token(request)
    header_token = request.headers.get(HEADER_NAME)
    if not cookie_token or not header_token:
        return False
    if len(header_token) > _MAX_TOKEN_LENGTH:
        return False
    return hmac.compare_digest(cookie_token, header_token)


def set_csrf_cookie(response: Response, token: str | None = None) -> str:
    value = token or generate_token()
    response.set_cookie(
        key=COOKIE_NAME,
        value=value,
        max_age=settings.session_max_age,
        httponly=False,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
    )
    return value


__all__ = [
    "COOKIE_NAME",
    "HEADER_NAME",
    "current_token",
    "generate_token",
    "is_valid_token",
    "request_matches",
    "set_csrf_cookie",
]
