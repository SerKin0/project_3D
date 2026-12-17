"""Пользователи: создание, роли и профиль."""

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.modules.orders.orm import Order
from app.modules.users.orm import (
    ROLE_ADMIN,
    ROLE_GUEST,
    ROLE_MODELER,
    ROLES,
    ROLE_STAFF,
    ROLE_STUDENT,
    User,
    normalize_roles,
    primary_role,
)
from app.security.session import revoke_user_sessions


class UserError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _verified_admin_email(email: str | None) -> bool:
    return bool(email and email in settings.admin_email_list)


async def get_or_create_user(
    db: AsyncSession,
    *,
    email: str | None = None,
    full_name: str = "",
    avatar_url: str | None = None,
    google_sub: str | None = None,
    telegram_id: int | None = None,
    telegram_username: str | None = None,
    email_verified: bool = False,
) -> User:
    """Найти пользователя по внешнему идентификатору или создать нового.

    Почта используется только для создания аккаунта или привязки старого
    аккаунта без пароля; локальный аккаунт с паролем по одной почте не
    привязывается — иначе предварительная регистрация чужой почты позволяла
    бы забрать аккаунт через OAuth.
    """
    normalized_email = email.lower().strip() if email else None
    user: User | None = None

    if google_sub:
        user = (await db.execute(select(User).where(User.google_sub == google_sub))).scalar_one_or_none()
    if user is None and telegram_id is not None:
        user = (await db.execute(select(User).where(User.telegram_id == telegram_id))).scalar_one_or_none()
    if user is None and normalized_email:
        existing = (
            await db.execute(select(User).where(User.email == normalized_email))
        ).scalar_one_or_none()
        if existing is not None:
            if existing.password_hash or existing.google_sub:
                raise UserError(
                    "Аккаунт с такой почтой уже существует. Войдите паролем или другим способом.",
                    409,
                )
            # Старый аккаунт без пароля (создан по почте до включения
            # паролей): привязываем после подтверждения почты провайдером.
            if email_verified:
                user = existing

    created = False
    if user is None:
        is_admin = email_verified and _verified_admin_email(normalized_email)
        roles = normalize_roles([ROLE_ADMIN]) if is_admin else normalize_roles([ROLE_GUEST])
        user = User(
            email=normalized_email,
            full_name=full_name.strip()[:255],
            avatar_url=avatar_url,
            google_sub=google_sub,
            telegram_id=telegram_id,
            telegram_username=telegram_username,
            role=primary_role(roles),
            roles=roles,
            email_verified=email_verified and bool(normalized_email),
        )
        db.add(user)
        await db.flush()
        created = True

    if google_sub:
        user.google_sub = google_sub
    if telegram_id is not None:
        user.telegram_id = telegram_id
    if telegram_username:
        user.telegram_username = telegram_username[:64]
        if not user.contact_telegram:
            user.contact_telegram = telegram_username[:64]
    if email_verified and normalized_email:
        user.email_verified = True
    if (
        email_verified
        and _verified_admin_email(normalized_email)
        and not user.is_admin
    ):
        roles = normalize_roles([*(user.roles or []), ROLE_ADMIN])
        user.roles = roles
        user.role = primary_role(roles)
    if full_name and not user.full_name:
        user.full_name = full_name.strip()[:255]
    if avatar_url and not user.avatar_url:
        user.avatar_url = avatar_url

    await db.commit()
    if created:
        await db.refresh(user)
    return user


async def get_user(db: AsyncSession, user_id: int) -> User | None:
    return await db.get(User, user_id)


def _clean_telegram(value: str) -> str:
    return value.strip().lstrip("@").strip()[:64]


async def update_profile(
    db: AsyncSession,
    user: User,
    *,
    full_name: str,
    contact_email: str | None = None,
    contact_telegram: str | None = None,
    modeler_bio: str | None = None,
    modeler_specialties: list[str] | None = None,
    portfolio_url: str | None = None,
    roles: list[str] | None = None,
) -> User:
    name = full_name.strip()
    if len(name) > 120:
        raise UserError("Имя слишком длинное")

    email = (contact_email or "").strip()
    if email and ("@" not in email or len(email) > 320):
        raise UserError("Укажите корректный email для связи")

    url = (portfolio_url or "").strip()
    if url and not (url.startswith("http://") or url.startswith("https://")):
        raise UserError("Ссылка на портфолио должна начинаться с http:// или https://")

    specialties = [
        item.strip()[:60]
        for item in (modeler_specialties or [])
        if item and item.strip()
    ][:40]
    bio = (modeler_bio or "").strip()[:1200]

    user.full_name = name[:255]
    user.contact_email = email or None
    user.contact_telegram = _clean_telegram(contact_telegram or "") or None
    user.modeler_bio = bio
    user.modeler_specialties = specialties
    user.portfolio_url = url[:512] or None

    if roles is not None:
        unknown = [role for role in roles if role not in ROLES]
        if unknown:
            raise UserError(f"Неизвестные роли: {', '.join(unknown)}")
        was_admin = user.has_role(ROLE_ADMIN)
        cleaned = normalize_roles([role for role in roles if role != ROLE_ADMIN])
        if was_admin:
            cleaned = normalize_roles([*cleaned, ROLE_ADMIN])
        user.roles = cleaned
        user.role = primary_role(cleaned)
        # Роль администратора не выдаётся сразу: она попадает в заявку и ждёт
        # подтверждения в админке.
        user.requested_roles = (
            [ROLE_ADMIN] if ROLE_ADMIN in roles and not was_admin else []
        )

    await db.commit()
    await db.refresh(user)
    return user


async def set_roles(db: AsyncSession, actor: User, target: User, roles: list[str]) -> User:
    unknown = [role for role in roles if role not in ROLES]
    if unknown:
        raise UserError(f"Неизвестные роли: {', '.join(unknown)}")
    cleaned = normalize_roles(roles)
    if target.id == actor.id and ROLE_ADMIN not in cleaned:
        raise UserError("Нельзя снять роль администратора с самого себя")
    target.roles = cleaned
    target.role = primary_role(cleaned)
    pending = [code for code in (target.requested_roles or []) if code in ROLES and code not in cleaned]
    target.requested_roles = pending
    await db.commit()
    await db.refresh(target)
    return target


async def set_requested_roles(db: AsyncSession, target: User, roles: list[str]) -> User:
    cleaned: list[str] = []
    for role in roles:
        if role in ROLES and role not in cleaned:
            cleaned.append(role)
    target.requested_roles = cleaned
    await db.commit()
    await db.refresh(target)
    return target


async def set_role(db: AsyncSession, actor: User, target: User, role: str) -> User:
    """Совместимый хелпер: назначить одну роль, сохранив остальные."""
    if role not in ROLES:
        raise UserError("Неизвестная роль")
    current = [code for code in (target.roles or []) if code != role]
    return await set_roles(db, actor, target, [*current, role])


async def set_active(db: AsyncSession, actor: User, target: User, is_active: bool) -> User:
    if target.id == actor.id and not is_active:
        raise UserError("Нельзя заблокировать самого себя")
    target.is_active = is_active
    await db.commit()
    if not is_active:
        # Блокировка должна немедленно завершать все активные сессии.
        await revoke_user_sessions(db, target.id)
    await db.refresh(target)
    return target


async def list_users_admin(db: AsyncSession, query: str = "") -> list[dict[str, Any]]:
    stmt = select(User).order_by(User.id)
    if query.strip():
        pattern = f"%{query.strip().lower()}%"
        stmt = stmt.where(
            func.lower(User.full_name).like(pattern)
            | func.lower(func.coalesce(User.email, "")).like(pattern)
        )
    users = list((await db.execute(stmt)).scalars().all())

    order_counts = dict(
        (await db.execute(select(Order.user_id, func.count(Order.id)).group_by(Order.user_id))).all()
    )

    return [
        {
            "user": user,
            "orders_count": int(order_counts.get(user.id, 0)),
        }
        for user in users
    ]


async def user_stats(db: AsyncSession, user_id: int) -> dict[str, int]:
    total = (await db.execute(select(func.count(Order.id)).where(Order.user_id == user_id))).scalar_one()
    active = (
        await db.execute(
            select(func.count(Order.id)).where(
                Order.user_id == user_id,
                Order.status.in_((Order.STATUS_NEW, Order.STATUS_ACCEPTED, Order.STATUS_PRINTING)),
            )
        )
    ).scalar_one()
    return {"orders_total": int(total), "orders_active": int(active)}


def modeler_payload(user: User) -> dict[str, Any]:
    specialties = user.modeler_specialties if isinstance(user.modeler_specialties, list) else []
    return {
        "id": user.id,
        "full_name": user.display_name,
        "avatar_url": user.avatar_url,
        "telegram": user.contact_telegram or user.telegram_username,
        "email": user.contact_email or user.email,
        "bio": user.modeler_bio or "",
        "specialties": [str(item) for item in specialties][:40],
        "portfolio_url": user.portfolio_url,
    }


async def list_modelers(db: AsyncSession) -> list[dict[str, Any]]:
    users = list(
        (
            await db.execute(
                select(User).where(User.is_active.is_(True)).order_by(User.id)
            )
        )
        .scalars()
        .all()
    )
    return [modeler_payload(user) for user in users if user.is_modeler]


__all__ = [
    "UserError",
    "ROLES",
    "ROLE_ADMIN",
    "ROLE_GUEST",
    "ROLE_MODELER",
    "ROLE_STAFF",
    "ROLE_STUDENT",
    "get_or_create_user",
    "get_user",
    "list_modelers",
    "list_users_admin",
    "modeler_payload",
    "set_active",
    "set_requested_roles",
    "set_role",
    "set_roles",
    "update_profile",
    "user_stats",
]
