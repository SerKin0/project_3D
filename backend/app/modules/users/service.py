"""Пользователи: создание, роли, баланс кредитов и профиль."""

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.modules.orders.orm import Order
from app.modules.users.orm import (
    ROLE_ADMIN,
    ROLE_MODELER,
    ROLES,
    ROLE_STAFF,
    ROLE_STUDENT,
    CreditTransaction,
    User,
    normalize_roles,
    primary_role,
)

STAFF_BONUS_REASON = "Стартовый баланс сотрудника"
WELCOME_REASON = "Приветственный бонус"


class UserError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


async def _count_users(db: AsyncSession) -> int:
    return int((await db.execute(select(func.count()).select_from(User))).scalar_one())


async def add_credits(
    db: AsyncSession,
    user_id: int,
    delta: int,
    reason: str,
    *,
    order_id: int | None = None,
    created_by: int | None = None,
) -> None:
    db.add(
        CreditTransaction(
            user_id=user_id,
            delta=delta,
            reason=reason[:250],
            order_id=order_id,
            created_by=created_by,
        )
    )


async def ensure_staff_bonus(db: AsyncSession, user: User) -> bool:
    """Один раз начислить сотруднику стартовый баланс вместо граммовой квоты."""
    if not user.is_staff or settings.staff_welcome_credits <= 0:
        return False
    exists = (
        await db.execute(
            select(func.count())
            .select_from(CreditTransaction)
            .where(
                CreditTransaction.user_id == user.id,
                CreditTransaction.reason == STAFF_BONUS_REASON,
            )
        )
    ).scalar_one()
    if exists:
        return False
    await add_credits(
        db,
        user.id,
        settings.staff_welcome_credits,
        STAFF_BONUS_REASON,
        created_by=user.id,
    )
    return True


async def get_or_create_user(
    db: AsyncSession,
    *,
    email: str | None = None,
    full_name: str = "",
    avatar_url: str | None = None,
    google_sub: str | None = None,
    telegram_id: int | None = None,
    telegram_username: str | None = None,
) -> User:
    normalized_email = email.lower().strip() if email else None
    user: User | None = None

    if google_sub:
        user = (await db.execute(select(User).where(User.google_sub == google_sub))).scalar_one_or_none()
    if user is None and telegram_id is not None:
        user = (await db.execute(select(User).where(User.telegram_id == telegram_id))).scalar_one_or_none()
    if user is None and normalized_email:
        user = (await db.execute(select(User).where(User.email == normalized_email))).scalar_one_or_none()

    created = False
    if user is None:
        is_first = await _count_users(db) == 0
        is_admin = (is_first and not settings.demo_mode) or bool(
            normalized_email and normalized_email in settings.admin_email_list
        )
        roles = normalize_roles([ROLE_ADMIN]) if is_admin else normalize_roles([ROLE_STUDENT])
        user = User(
            email=normalized_email,
            full_name=full_name.strip()[:255],
            avatar_url=avatar_url,
            google_sub=google_sub,
            telegram_id=telegram_id,
            telegram_username=telegram_username,
            role=primary_role(roles),
            roles=roles,
        )
        db.add(user)
        await db.flush()
        created = True
        if settings.welcome_credits > 0:
            await add_credits(db, user.id, settings.welcome_credits, WELCOME_REASON, created_by=user.id)
        if is_admin:
            await ensure_staff_bonus(db, user)

    if google_sub:
        user.google_sub = google_sub
    if telegram_id is not None:
        user.telegram_id = telegram_id
    if telegram_username:
        user.telegram_username = telegram_username[:64]
        if not user.contact_telegram:
            user.contact_telegram = telegram_username[:64]
    if normalized_email and not user.email:
        user.email = normalized_email
    if normalized_email in settings.admin_email_list and not user.is_admin:
        roles = normalize_roles([*(user.roles or []), ROLE_ADMIN])
        user.roles = roles
        user.role = primary_role(roles)
        await ensure_staff_bonus(db, user)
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


async def balance_credits(db: AsyncSession, user_id: int) -> int:
    total = (
        await db.execute(
            select(func.coalesce(func.sum(CreditTransaction.delta), 0)).where(
                CreditTransaction.user_id == user_id
            )
        )
    ).scalar_one()
    return int(total)


async def transactions(db: AsyncSession, user_id: int, limit: int = 50) -> list[CreditTransaction]:
    stmt = (
        select(CreditTransaction)
        .where(CreditTransaction.user_id == user_id)
        .order_by(CreditTransaction.id.desc())
        .limit(min(limit, 200))
    )
    return list((await db.execute(stmt)).scalars().all())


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
        item.strip()[:40]
        for item in (modeler_specialties or [])
        if item and item.strip()
    ][:8]
    bio = (modeler_bio or "").strip()[:1200]

    user.full_name = name[:255]
    user.contact_email = email or None
    user.contact_telegram = _clean_telegram(contact_telegram or "") or None
    user.modeler_bio = bio
    user.modeler_specialties = specialties
    user.portfolio_url = url[:512] or None
    await db.commit()
    await db.refresh(user)
    return user


async def grant_credits(
    db: AsyncSession, actor: User, target: User, delta: int, reason: str
) -> int:
    if delta == 0:
        raise UserError("Сумма должна быть не равна нулю")
    if abs(delta) > 100_000:
        raise UserError("Слишком большая сумма")
    await add_credits(
        db, target.id, delta, reason or "Корректировка администратором", created_by=actor.id
    )
    await db.commit()
    return await balance_credits(db, target.id)


async def set_roles(db: AsyncSession, actor: User, target: User, roles: list[str]) -> User:
    unknown = [role for role in roles if role not in ROLES]
    if unknown:
        raise UserError(f"Неизвестные роли: {', '.join(unknown)}")
    cleaned = normalize_roles(roles)
    if target.id == actor.id and ROLE_ADMIN not in cleaned:
        raise UserError("Нельзя снять роль администратора с самого себя")
    target.roles = cleaned
    target.role = primary_role(cleaned)
    await ensure_staff_bonus(db, target)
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

    balances = dict(
        (
            await db.execute(
                select(CreditTransaction.user_id, func.coalesce(func.sum(CreditTransaction.delta), 0)).group_by(
                    CreditTransaction.user_id
                )
            )
        ).all()
    )
    order_counts = dict(
        (await db.execute(select(Order.user_id, func.count(Order.id)).group_by(Order.user_id))).all()
    )

    return [
        {
            "user": user,
            "balance_credits": int(balances.get(user.id, 0)),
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
        "specialties": [str(item) for item in specialties][:8],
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
    "STAFF_BONUS_REASON",
    "UserError",
    "ROLES",
    "ROLE_ADMIN",
    "ROLE_MODELER",
    "ROLE_STAFF",
    "ROLE_STUDENT",
    "add_credits",
    "balance_credits",
    "ensure_staff_bonus",
    "get_or_create_user",
    "get_user",
    "grant_credits",
    "list_modelers",
    "list_users_admin",
    "modeler_payload",
    "set_active",
    "set_role",
    "set_roles",
    "transactions",
    "update_profile",
    "user_stats",
]
