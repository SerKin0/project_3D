"""Настройки приложения (читаются из переменных окружения / .env)."""

from functools import cached_property

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "3D-печать ННГУ"
    app_version: str = "0.1.0"
    environment: str = "development"

    # Публичный адрес фронтенда (через него же проксируется /api)
    public_url: str = "http://localhost:8080"
    cors_origins: str = "http://localhost:5173,http://localhost:8080,http://127.0.0.1:5173"

    secret_key: str = "dev-secret-change-me"
    session_max_age: int = 60 * 60 * 24 * 30

    # По умолчанию — SQLite, чтобы backend можно было запустить без инфраструктуры.
    # В docker-compose переопределяется на postgresql+asyncpg://...
    database_url: str = "sqlite+aiosqlite:///./print3d.db"

    upload_dir: str = "./uploads"
    max_upload_mb: int = 200
    max_preview_mb: int = 60
    max_analyze_mb: int = 80

    demo_mode: bool = True
    welcome_credits: int = 100
    staff_monthly_quota_g: int = 200

    google_client_id: str | None = None
    google_client_secret: str | None = None

    telegram_bot_token: str | None = None
    telegram_bot_username: str | None = None

    llm_api_key: str | None = None
    llm_base_url: str = "https://openrouter.ai/api/v1"
    llm_model: str = "openai/gpt-4o-mini"

    admin_emails: str = ""

    @cached_property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @cached_property
    def admin_email_list(self) -> list[str]:
        return [email.strip().lower() for email in self.admin_emails.split(",") if email.strip()]

    @property
    def google_configured(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret)

    @property
    def telegram_configured(self) -> bool:
        return bool(self.telegram_bot_token and self.telegram_bot_username)

    @property
    def assistant_configured(self) -> bool:
        return bool(self.llm_api_key)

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


settings = Settings()
