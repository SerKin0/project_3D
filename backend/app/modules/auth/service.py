"""Вход через демо-роли, Google и Telegram."""

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.modules.users import service as users_service
from app.modules.users.orm import (
    ROLE_ADMIN,
    ROLE_MODELER,
    ROLE_PRINTER,
    ROLE_STAFF,
    ROLE_STUDENT,
    User,
    normalize_roles,
    primary_role,
)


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
    extra_roles: tuple[str, ...] = field(default_factory=tuple)
    contact_telegram: str | None = None
    modeler_specialties: tuple[str, ...] = field(default_factory=tuple)
    modeler_bio: str = ""


DEMO_PERSONAS: dict[str, DemoPersona] = {
    ROLE_STUDENT: DemoPersona(
        role=ROLE_STUDENT,
        email="student@demo.local",
        full_name="Демо-студент",
        description="Заказчик: печать со складским пластиком или своей катушкой",
    ),
    ROLE_STAFF: DemoPersona(
        role=ROLE_STAFF,
        email="staff@demo.local",
        full_name="Демо-сотрудник",
        description="Сотрудник кафедры: заявки и связь с печатниками",
        contact_telegram="demo_staff",
    ),
    ROLE_MODELER: DemoPersona(
        role=ROLE_MODELER,
        email="modeler@demo.local",
        full_name="Демо-моделист",
        description="Разработка моделей: CAD, Blender, реверс-инжиниринг",
        contact_telegram="demo_modeler",
        modeler_specialties=("CAD", "Blender", "Реверс-инжиниринг"),
        modeler_bio="Готовлю технические модели по чертежам и эскизам, печатаю прототипы.",
    ),
    ROLE_PRINTER: DemoPersona(
        role=ROLE_PRINTER,
        email="printer@demo.local",
        full_name="Демо-печатник",
        description="Мастерская: приём заказов, печать, отказ с причиной",
        contact_telegram="demo_printer",
    ),
    ROLE_ADMIN: DemoPersona(
        role=ROLE_ADMIN,
        email="admin@demo.local",
        full_name="Демо-администратор",
        description="Администратор: заявки, роли, склад, принтеры",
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
    roles = normalize_roles([persona.role])
    user.roles = roles
    user.role = primary_role(roles)
    if persona.contact_telegram:
        user.contact_telegram = persona.contact_telegram
    if persona.modeler_specialties:
        user.modeler_specialties = list(persona.modeler_specialties)
    if persona.modeler_bio:
        user.modeler_bio = persona.modeler_bio
    await db.commit()
    await db.refresh(user)

    # Демо-печатник получает стартовую полку, чтобы библиотека и общая
    # палитра были видны сразу после входа.
    if ROLE_PRINTER in roles:
        from app.modules.materials import service as materials_service

        await materials_service.seed_demo_library(db, user.id)
    return user


async def email_login(db: AsyncSession, email: str) -> User:
    """Вход по почте. Пароль не сверяется: важно, что он введён и почта корректна."""
    user = await users_service.get_or_create_user(
        db,
        email=email,
        full_name=email.split("@", 1)[0],
    )
    if not user.is_active:
        raise AuthError("Аккаунт заблокирован. Напишите администратору", 403)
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
        telegram_username=username or None,
    )


async def find_user(db: AsyncSession, user_id: int) -> User | None:
    return (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
