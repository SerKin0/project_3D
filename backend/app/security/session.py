"""Cookie-сессии: подписанный идентификатор пользователя."""

from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app.config import settings

COOKIE_NAME = "print3d_session"

_serializer = URLSafeTimedSerializer(settings.secret_key, salt="3d-print-session")


def read_session_value(value: str | None) -> int | None:
    if not value:
        return None
    try:
        data = _serializer.loads(value, max_age=settings.session_max_age)
    except (BadSignature, SignatureExpired, TypeError, ValueError):
        return None
    user_id = data.get("uid") if isinstance(data, dict) else None
    return user_id if isinstance(user_id, int) else None


def set_session_cookie(response, user_id: int) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=_serializer.dumps({"uid": user_id}),
        max_age=settings.session_max_age,
        httponly=True,
        samesite="lax",
        secure=settings.public_url.startswith("https://"),
        path="/",
    )


def clear_session_cookie(response) -> None:
    response.delete_cookie(COOKIE_NAME, path="/")
