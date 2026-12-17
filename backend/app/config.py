"""Настройки приложения (читаются из переменных окружения / .env)."""

from functools import cached_property

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_SECRETS = {"dev-secret-change-me", "change-me-to-a-long-random-string", "change-me", "secret"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "3D-печать ННГУ"
    app_version: str = "0.2.0"
    environment: str = "development"

    # Публичный адрес фронтенда (через него же проксируется /api)
    public_url: str = "http://localhost:8080"
    cors_origins: str = "http://localhost:5173,http://localhost:8080,http://127.0.0.1:5173"

    secret_key: str = "dev-secret-change-me"
    # Абсолютный срок жизни серверной сессии. Работу с истёкшей сессией
    # запрещает БД, а не только cookie.
    session_max_age: int = 60 * 60 * 24 * 7
    session_last_used_update_seconds: int = 300

    # По умолчанию — SQLite, чтобы backend можно было запустить без инфраструктуры.
    # В docker-compose переопределяется на postgresql+asyncpg://...
    database_url: str = "sqlite+aiosqlite:///./print3d.db"

    upload_dir: str = "./uploads"
    max_upload_mb: int = 200
    max_preview_mb: int = 60
    max_analyze_mb: int = 80

    # Регистрация по почте и паролю. Можно выключить на закрытом стенде.
    registration_enabled: bool = True

    # Защита от перебора: число неудач в окне и длительность блокировки.
    login_max_attempts: int = 5
    login_ip_max_attempts: int = 30
    login_attempt_window_seconds: int = 15 * 60
    login_lockout_seconds: int = 15 * 60
    registration_max_attempts: int = 20
    registration_window_seconds: int = 60 * 60

    # Экономика: внутренняя валюта — рубль.
    machine_hour_rub: float = 15.0
    min_price_rub: float = 20.0

    google_client_id: str | None = None
    google_client_secret: str | None = None

    telegram_bot_token: str | None = None
    telegram_bot_username: str | None = None

    admin_emails: str = ""

    @cached_property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @cached_property
    def admin_email_list(self) -> list[str]:
        return [email.strip().lower() for email in self.admin_emails.split(",") if email.strip()]

    @property
    def cookie_secure(self) -> bool:
        return self.public_url.lower().startswith("https://")

    @property
    def google_configured(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret)

    @property
    def telegram_configured(self) -> bool:
        return bool(self.telegram_bot_token and self.telegram_bot_username)

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def max_preview_bytes(self) -> int:
        return self.max_preview_mb * 1024 * 1024

    @property
    def max_analyze_bytes(self) -> int:
        return self.max_analyze_mb * 1024 * 1024

    @property
    def is_production(self) -> bool:
        return self.environment.lower() in {"production", "prod"}

    @model_validator(mode="after")
    def _check_production_secrets(self) -> "Settings":
        if not self.is_production:
            return self
        if self.secret_key in _INSECURE_SECRETS or len(self.secret_key) < 32:
            raise ValueError(
                "В production задайте SECRET_KEY длиной не менее 32 случайных символов"
            )
        if not self.cookie_secure:
            raise ValueError("В production PUBLIC_URL должен начинаться с https://")
        return self


settings = Settings()
