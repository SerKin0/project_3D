"""Пользователи и роли."""

from datetime import datetime, timezone

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

ROLE_GUEST = "guest"
ROLE_STUDENT = "student"
ROLE_STAFF = "staff"
ROLE_MODELER = "modeler"
ROLE_PRINTER = "printer"
ROLE_ADMIN = "admin"

# Порядок важен для выбора «главной» роли в интерфейсе.
ROLES = (ROLE_GUEST, ROLE_STUDENT, ROLE_MODELER, ROLE_PRINTER, ROLE_STAFF, ROLE_ADMIN)
DEFAULT_ROLES = [ROLE_GUEST]

ROLE_LABELS = {
    ROLE_GUEST: "Гость",
    ROLE_STUDENT: "Студент",
    ROLE_MODELER: "3D-моделист",
    ROLE_PRINTER: "Печатник",
    ROLE_STAFF: "Сотрудник",
    ROLE_ADMIN: "Администратор",
}


def primary_role(roles: list[str] | tuple[str, ...], fallback: str = ROLE_GUEST) -> str:
    """Самая «сильная» роль из набора, для бейджа и обратной совместимости."""
    present = set(roles)
    for code in reversed(ROLES):
        if code in present:
            return code
    return fallback


def normalize_roles(values: list[str] | tuple[str, ...] | None) -> list[str]:
    """Гость — роль по умолчанию; она не совмещается с другими ролями."""
    cleaned: list[str] = []
    for value in values or []:
        if value in ROLES and value not in cleaned:
            cleaned.append(value)
    if not cleaned:
        return [ROLE_GUEST]
    if len(cleaned) > 1 and ROLE_GUEST in cleaned:
        cleaned.remove(ROLE_GUEST)
    return cleaned


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str | None] = mapped_column(String(320), unique=True, nullable=True, index=True)
    google_sub: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    telegram_id: Mapped[int | None] = mapped_column(BigInteger, unique=True, nullable=True)
    telegram_username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    full_name: Mapped[str] = mapped_column(String(255), default="")
    avatar_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)

    # Локальный пароль (scrypt) и подтверждение почты. Пользователь может
    # входить только через OAuth/Telegram — тогда password_hash пустой.
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    password_changed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Главная роль хранится для совместимости и сортировки; полный набор — в roles.
    role: Mapped[str] = mapped_column(String(20), default=ROLE_GUEST, index=True)
    roles: Mapped[list] = mapped_column(JSON, default=lambda: list(DEFAULT_ROLES))
    requested_roles: Mapped[list] = mapped_column(JSON, default=list)

    # Контакты для страницы моделистов и связи печатника с заказчиком.
    contact_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    contact_telegram: Mapped[str | None] = mapped_column(String(64), nullable=True)
    modeler_bio: Mapped[str] = mapped_column(Text, default="")
    modeler_specialties: Mapped[list] = mapped_column(JSON, default=list)
    portfolio_url: Mapped[str | None] = mapped_column(String(512), nullable=True)

    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now()
    )

    def has_role(self, code: str) -> bool:
        if code == self.role:
            return True
        return code in (self.roles or [])

    @property
    def has_password(self) -> bool:
        return bool(self.password_hash)

    @property
    def is_admin(self) -> bool:
        return self.has_role(ROLE_ADMIN)

    @property
    def is_staff(self) -> bool:
        return self.is_admin or self.has_role(ROLE_STAFF)

    @property
    def is_modeler(self) -> bool:
        return self.has_role(ROLE_MODELER)

    @property
    def is_printer(self) -> bool:
        return self.is_admin or self.has_role(ROLE_PRINTER)

    @property
    def display_name(self) -> str:
        return self.full_name or (self.email or "Пользователь")

    @property
    def effective_roles(self) -> list[str]:
        return normalize_roles([*(self.roles or []), self.role])


__all__ = [
    "DEFAULT_ROLES",
    "ROLE_ADMIN",
    "ROLE_GUEST",
    "ROLE_LABELS",
    "ROLE_MODELER",
    "ROLE_PRINTER",
    "ROLE_STAFF",
    "ROLE_STUDENT",
    "ROLES",
    "User",
    "normalize_roles",
    "primary_role",
    "utcnow",
]
