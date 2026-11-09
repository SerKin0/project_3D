"""Google OAuth 2.0 (Authorization Code) без сторонних SDK."""

from urllib.parse import urlencode

import httpx
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app.config import settings

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"

_state_serializer = URLSafeTimedSerializer(settings.secret_key, salt="google-oauth-state")


def redirect_uri() -> str:
    return f"{settings.public_url.rstrip('/')}/api/auth/google/callback"


def make_state() -> str:
    return _state_serializer.dumps({"purpose": "google-login"})


def verify_state(state: str | None) -> bool:
    if not state:
        return False
    try:
        data = _state_serializer.loads(state, max_age=900)
    except (BadSignature, SignatureExpired):
        return False
    return isinstance(data, dict) and data.get("purpose") == "google-login"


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
