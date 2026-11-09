"""Пользователи: создание, баланс, квота, роли."""

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.modules.orders.orm import Order
from app.modules.users.orm import (
    ROLE_ADMIN,
    ROLE_STAFF,
    ROLE_STUDENT,
    ROLES,
    CreditTransaction,
    QuotaAdjustment,
    User,
)


class UserError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def month_bounds(now: datetime | None = None) -> tuple[datetime, datetime]:
    now = now or datetime.now(timezone.utc)
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    end = start.replace(year=start.year + 1, month=1) if start.month == 12 else start.replace(month=start.month + 1)
    return start, end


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
    db.add(CreditTransaction(user_id=user_id, delta=delta, reason=reason[:250], order_id=order_id, created_by=created_by))


async def get_or_create_user(
    db: AsyncSession,
    *,
    email: str | None = None,
    full_name: str = "",
    avatar_url: str | None = None,
    google_sub: str | None = None,
    telegram_id: int | None = None,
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
        role = ROLE_ADMIN if is_first else ROLE_STUDENT
        if normalized_email and normalized_email in settings.admin_email_list:
            role = ROLE_ADMIN
        user = User(
            email=normalized_email,
            full_name=full_name.strip()[:255],
            avatar_url=avatar_url,
            google_sub=google_sub,
            telegram_id=telegram_id,
            role=role,
        )
        db.add(user)
        await db.flush()
        created = True
        if settings.welcome_credits > 0:
            await add_credits(
                db,
                user.id,
                settings.welcome_credits,
                "Приветственный бонус",
                created_by=user.id,
            )

    if google_sub:
        user.google_sub = google_sub
    if telegram_id is not None:
        user.telegram_id = telegram_id
    if normalized_email and not user.email:
        user.email = normalized_email
    if normalized_email and normalized_email in settings.admin_email_list and user.role != ROLE_ADMIN:
        user.role = ROLE_ADMIN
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
        await db.execute(select(func.coalesce(func.sum(CreditTransaction.delta), 0)).where(CreditTransaction.user_id == user_id))
    ).scalar_one()
    return int(total)


async def quota_info(db: AsyncSession, user: User) -> dict[str, Any] | None:
    if not user.is_staff:
        return None
    start, end = month_bounds()
    used = (
        await db.execute(
            select(func.coalesce(func.sum(Order.weight_g), 0.0)).where(
                Order.user_id == user.id,
                Order.billing == "quota",
                Order.status.in_(Order.ACTIVE_STATUSES),
                Order.created_at >= start,
                Order.created_at < end,
            )
        )
    ).scalar_one()
    adjustment = (
        await db.execute(
            select(func.coalesce(func.sum(QuotaAdjustment.delta_g), 0)).where(
                QuotaAdjustment.user_id == user.id,
                QuotaAdjustment.created_at >= start,
                QuotaAdjustment.created_at < end,
            )
        )
    ).scalar_one()
    total = max(0, settings.staff_monthly_quota_g + int(adjustment))
    used_value = round(float(used), 1)
    return {
        "total": total,
        "used": used_value,
        "remaining": round(max(0.0, total - used_value), 1),
        "resets_at": end,
    }


async def quota_used_g(db: AsyncSession, user_id: int) -> float:
    start, end = month_bounds()
    value = (
        await db.execute(
            select(func.coalesce(func.sum(Order.weight_g), 0.0)).where(
                Order.user_id == user_id,
                Order.billing == "quota",
                Order.status.in_(Order.ACTIVE_STATUSES),
                Order.created_at >= start,
                Order.created_at < end,
            )
        )
    ).scalar_one()
    return float(value)


async def transactions(db: AsyncSession, user_id: int, limit: int = 50) -> list[CreditTransaction]:
    stmt = (
        select(CreditTransaction)
        .where(CreditTransaction.user_id == user_id)
        .order_by(CreditTransaction.id.desc())
        .limit(min(limit, 200))
    )
    return list((await db.execute(stmt)).scalars().all())


async def update_profile(db: AsyncSession, user: User, full_name: str) -> User:
    name = full_name.strip()
    if len(name) > 120:
        raise UserError("Имя слишком длинное")
    user.full_name = name[:255]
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
    await add_credits(db, target.id, delta, reason or "Корректировка администратором", created_by=actor.id)
    await db.commit()
    return await balance_credits(db, target.id)


async def adjust_quota(db: AsyncSession, actor: User, target: User, delta_g: int, reason: str) -> None:
    if delta_g == 0:
        raise UserError("Корректировка должна быть не равна нулю")
    if abs(delta_g) > 100_000:
        raise UserError("Слишком большая корректировка")
    db.add(
        QuotaAdjustment(
            user_id=target.id,
            delta_g=delta_g,
            reason=(reason or "Корректировка администратором")[:250],
            created_by=actor.id,
        )
    )
    await db.commit()


async def set_role(db: AsyncSession, actor: User, target: User, role: str) -> User:
    if role not in ROLES:
        raise UserError("Неизвестная роль")
    if target.id == actor.id and role != ROLE_ADMIN:
        raise UserError("Нельзя снять роль администратора с самого себя")
    target.role = role
    await db.commit()
    await db.refresh(target)
    return target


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
        stmt = stmt.where(func.lower(User.full_name).like(pattern) | func.lower(func.coalesce(User.email, "")).like(pattern))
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

    result = []
    for user in users:
        result.append(
            {
                "user": user,
                "balance_credits": int(balances.get(user.id, 0)),
                "orders_count": int(order_counts.get(user.id, 0)),
                "quota": await quota_info(db, user),
            }
        )
    return result


async def user_stats(db: AsyncSession, user_id: int) -> dict[str, int]:
    total = (await db.execute(select(func.count(Order.id)).where(Order.user_id == user_id))).scalar_one()
    active = (
        await db.execute(
            select(func.count(Order.id)).where(
                Order.user_id == user_id, Order.status.in_((Order.STATUS_NEW, Order.STATUS_ACCEPTED, Order.STATUS_PRINTING))
            )
        )
    ).scalar_one()
    return {"orders_total": int(total), "orders_active": int(active)}


async def get_balance_row(db: AsyncSession, user_id: int) -> int:
    return await balance_credits(db, user_id)


__all__ = [
    "UserError",
    "ROLES",
    "ROLE_ADMIN",
    "ROLE_STAFF",
    "ROLE_STUDENT",
    "add_credits",
    "adjust_quota",
    "balance_credits",
    "get_or_create_user",
    "get_user",
    "grant_credits",
    "list_users_admin",
    "month_bounds",
    "quota_info",
    "quota_used_g",
    "set_active",
    "set_role",
    "transactions",
    "update_profile",
    "user_stats",
]
