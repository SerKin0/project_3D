"""Вход через демо-роли, Google и Telegram."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.modules.users import service as users_service
from app.modules.users.orm import ROLE_ADMIN, ROLE_STAFF, ROLE_STUDENT, User


class AuthError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class DemoPersona:
    role: str
    email: str
    full_name: str
    description: str


DEMO_PERSONAS: dict[str, DemoPersona] = {
    ROLE_STUDENT: DemoPersona(
        role=ROLE_STUDENT,
        email="student@demo.local",
        full_name="Демо-студент",
        description="Обычный пользователь: оплата кредитами",
    ),
    ROLE_STAFF: DemoPersona(
        role=ROLE_STAFF,
        email="staff@demo.local",
        full_name="Демо-сотрудник",
        description="Сотрудник кафедры: 200 г PLA/PETG в месяц бесплатно",
    ),
    ROLE_ADMIN: DemoPersona(
        role=ROLE_ADMIN,
        email="admin@demo.local",
        full_name="Демо-администратор",
        description="Администратор: заявки, роли, принтеры, кредиты",
    ),
}


async def demo_login(db: AsyncSession, role: str) -> User:
    if not settings.demo_mode:
        raise AuthError("Демо-вход отключён", 403)
    persona = DEMO_PERSONAS.get(role)
    if persona is None:
        raise AuthError("Неизвестная демо-роль", 422)

    user = await users_service.get_or_create_user(
        db,
        email=persona.email,
        full_name=persona.full_name,
    )
    if user.role != persona.role:
        user.role = persona.role
        await db.commit()
        await db.refresh(user)
    return user


async def google_login(db: AsyncSession, claims: dict) -> User:
    email = (claims.get("email") or "").lower() or None
    if claims.get("email_verified") is False:
        email = None
    return await users_service.get_or_create_user(
        db,
        email=email,
        full_name=claims.get("name") or "",
        avatar_url=claims.get("picture"),
        google_sub=claims.get("sub"),
    )


async def telegram_login(db: AsyncSession, payload: dict) -> User:
    telegram_id = int(payload["id"])
    first_name = str(payload.get("first_name") or "").strip()
    last_name = str(payload.get("last_name") or "").strip()
    username = str(payload.get("username") or "").strip()
    full_name = " ".join(part for part in (first_name, last_name) if part) or username or "Пользователь Telegram"
    return await users_service.get_or_create_user(
        db,
        full_name=full_name,
        avatar_url=payload.get("photo_url"),
        telegram_id=telegram_id,
    )


async def find_user(db: AsyncSession, user_id: int) -> User | None:
    return (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
