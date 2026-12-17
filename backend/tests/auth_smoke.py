"""Проверка защиты авторизации: пароли, сессии, CSRF, перебор.

Запуск из каталога ``backend``::

    python tests/auth_smoke.py
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./auth_smoke.db")
os.environ.setdefault("UPLOAD_DIR", "./auth_smoke_uploads")
os.environ.setdefault("ADMIN_EMAILS", "reserved-admin@example.com")

for suffix in ("", "-wal", "-shm"):
    Path(f"auth_smoke.db{suffix}").unlink(missing_ok=True)
shutil.rmtree("auth_smoke_uploads", ignore_errors=True)

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

PASSWORD = "Auth-Smoke-Pass-2026!"
NEW_PASSWORD = "Auth-Smoke-New-2026!"


class CsrfClient:
    def __init__(self, client: TestClient) -> None:
        self._client = client

    def _token(self) -> str:
        token = self._client.cookies.get("print3d_csrf")
        if not token:
            self._client.get("/api/auth/config")
            token = self._client.cookies.get("print3d_csrf")
        return token or ""

    def request(self, method: str, url: str, **kwargs):
        if method.upper() in {"POST", "PUT", "PATCH", "DELETE"}:
            headers = dict(kwargs.pop("headers", {}) or {})
            headers.setdefault("X-CSRF-Token", self._token())
            kwargs["headers"] = headers
        return self._client.request(method, url, **kwargs)

    def get(self, url: str, **kwargs):
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs):
        return self.request("POST", url, **kwargs)


def expect(response, status: int, label: str) -> None:
    if response.status_code != status:
        raise SystemExit(f"{label}: {response.status_code} {response.text[:500]}")
    print(f"OK {label}: {response.status_code}")


with TestClient(app) as raw_client:
    client = CsrfClient(raw_client)

    expect(client.post("/api/auth/demo", json={"role": "admin"}), 404, "demo endpoint removed")

    # Регистрация зарезервированной почты администратора запрещена.
    expect(
        client.post(
            "/api/auth/register",
            json={
                "email": "reserved-admin@example.com",
                "password": PASSWORD,
                "full_name": "Attacker",
            },
        ),
        403,
        "registration cannot claim admin email",
    )

    expect(
        client.post(
            "/api/auth/register",
            json={
                "email": "first@example.com",
                "password": PASSWORD,
                "full_name": "First User",
            },
        ),
        201,
        "register first user",
    )
    first = client.get("/api/auth/me")
    expect(first, 200, "me after register")
    assert first.json()["user"]["roles"] == ["guest"], first.json()

    # Cookie сессии: HttpOnly и SameSite=Lax.
    login_response = None
    client.post("/api/auth/logout")
    login_response = client.post(
        "/api/auth/login", json={"email": "first@example.com", "password": PASSWORD}
    )
    expect(login_response, 200, "login after logout")
    cookies = "\n".join(login_response.headers.get_list("set-cookie"))
    assert "print3d_session=" in cookies and "HttpOnly" in cookies, cookies
    assert "SameSite=lax" in cookies or "samesite=lax" in cookies, cookies

    # Второй вход создаёт ещё одну серверную сессию; старую сохраняем.
    old_session = raw_client.cookies.get("print3d_session")
    assert old_session
    expect(
        client.post(
            "/api/auth/login", json={"email": "first@example.com", "password": PASSWORD}
        ),
        200,
        "second login",
    )
    assert raw_client.cookies.get("print3d_session") != old_session

    # Смена пароля завершает остальные сессии, текущую оставляет.
    expect(
        client.post(
            "/api/auth/password",
            json={"current_password": "Wrong-Pass-2026!", "new_password": NEW_PASSWORD},
        ),
        400,
        "password change requires current password",
    )
    expect(
        client.post(
            "/api/auth/password",
            json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        ),
        200,
        "password changed",
    )
    expect(client.get("/api/auth/me"), 200, "current session survives password change")

    raw_client.cookies.set("print3d_session", old_session)
    expect(client.get("/api/auth/me"), 401, "other session revoked after password change")
    raw_client.cookies.delete("print3d_session")
    expect(
        client.post(
            "/api/auth/login", json={"email": "first@example.com", "password": PASSWORD}
        ),
        401,
        "old password no longer works",
    )
    expect(
        client.post(
            "/api/auth/login",
            json={"email": "first@example.com", "password": NEW_PASSWORD},
        ),
        200,
        "new password works",
    )
    client.post("/api/auth/logout")

    # Перебор пароля блокирует и почту, и адрес.
    expect(
        client.post(
            "/api/auth/register",
            json={
                "email": "locked@example.com",
                "password": PASSWORD,
                "full_name": "Locked User",
            },
        ),
        201,
        "register lockout user",
    )
    client.post("/api/auth/logout")
    for attempt in range(5):
        expect(
            client.post(
                "/api/auth/login",
                json={"email": "locked@example.com", "password": f"Wrong-Pass-{attempt}!"},
            ),
            401,
            f"wrong password {attempt + 1}",
        )
    expect(
        client.post(
            "/api/auth/login",
            json={"email": "locked@example.com", "password": PASSWORD},
        ),
        429,
        "login locked after failures",
    )

    # CSRF-заголовок обязателен (сырой клиент без него).
    raw_post = raw_client.post("/api/auth/login", json={"email": "x@example.com", "password": "x"})
    expect(raw_post, 403, "csrf header required")

    expect(client.get("/api/auth/config"), 200, "auth config")
    config = client.get("/api/auth/config").json()
    assert "demo_mode" not in config, config
    assert config["registration_enabled"] is True, config

print("AUTH SMOKE OK")
shutil.rmtree("auth_smoke_uploads", ignore_errors=True)
for suffix in ("", "-wal", "-shm"):
    Path(f"auth_smoke.db{suffix}").unlink(missing_ok=True)
