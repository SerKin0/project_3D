"""Google OAuth 2.0 (Authorization Code) без сторонних SDK."""

import hmac
import secrets
from urllib.parse import urlencode

import httpx
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app.config import settings

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
STATE_COOKIE_NAME = "print3d_oauth_state"
STATE_MAX_AGE = 600

_state_serializer = URLSafeTimedSerializer(settings.secret_key, salt="google-oauth-state")


def redirect_uri() -> str:
    return f"{settings.public_url.rstrip('/')}/api/auth/google/callback"


def make_state() -> tuple[str, str]:
    """Вернуть подписанный state и nonce для привязки к браузеру через cookie."""
    nonce = secrets.token_urlsafe(24)
    state = _state_serializer.dumps({"purpose": "google-login", "nonce": nonce})
    return state, nonce


def verify_state(state: str | None, nonce: str | None) -> bool:
    if not state or not nonce:
        return False
    try:
        data = _state_serializer.loads(state, max_age=STATE_MAX_AGE)
    except (BadSignature, SignatureExpired):
        return False
    if not isinstance(data, dict) or data.get("purpose") != "google-login":
        return False
    expected = data.get("nonce")
    return isinstance(expected, str) and hmac.compare_digest(expected, nonce)


def build_auth_url(state: str) -> str:
    query = urlencode(
        {
            "client_id": settings.google_client_id or "",
            "redirect_uri": redirect_uri(),
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
            "prompt": "select_account",
            "access_type": "online",
        }
    )
    return f"{AUTH_URL}?{query}"


async def exchange_code(code: str) -> dict:
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.post(
            TOKEN_URL,
            data={
                "code": code,
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "redirect_uri": redirect_uri(),
                "grant_type": "authorization_code",
            },
            headers={"Accept": "application/json"},
        )
    if response.status_code != 200:
        raise ValueError(f"Google token exchange failed: {response.status_code}")
    return response.json()


async def fetch_userinfo(access_token: str) -> dict:
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.get(USERINFO_URL, headers={"Authorization": f"Bearer {access_token}"})
    if response.status_code != 200:
        raise ValueError(f"Google userinfo failed: {response.status_code}")
    data = response.json()
    if not data.get("sub"):
        raise ValueError("Google userinfo has no subject")
    return data
