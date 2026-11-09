"""Админка: сводка, заявки, пользователи, привилегии, принтеры."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.connection import get_db
from app.deps import require_admin
from app.modules.admin.models import (
    AdminStatsOut,
    AdminUserUpdateIn,
    AdminUsersOut,
    CreditsResultOut,
    QuotaChangeResultOut,
)
from app.modules.orders import service as orders_service
from app.modules.orders.models import AdminOrderUpdateIn, OrderDetailOut, OrderOut
from app.modules.users import service as users_service
from app.modules.users.models import AdminUserOut, GrantCreditsIn, QuotaAdjustIn, UserOut
from app.modules.users.orm import User

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


@router.get("/stats", response_model=AdminStatsOut)
async def stats(db: AsyncSession = Depends(get_db)) -> AdminStatsOut:
    data = await orders_service.admin_stats(db)
    recent = await orders_service.recent_orders(db, limit=6)
    return AdminStatsOut(**data, recent=[OrderOut.model_validate(order) for order in recent])


@router.get("/orders", response_model=list[OrderOut])
async def admin_orders(
    actor: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    status: str | None = Query(None),
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[OrderOut]:
    try:
        orders = await orders_service.list_orders(
            db, actor, status=status, scope="all", limit=limit, offset=offset
        )
    except orders_service.OrderError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    return [OrderOut.model_validate(order) for order in orders]


@router.patch("/orders/{order_id}", response_model=OrderDetailOut)
async def update_order(
    order_id: int,
    payload: AdminOrderUpdateIn,
    actor: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> OrderDetailOut:
    try:
        order = await orders_service.get_order(db, order_id, actor)
        values = payload.model_dump(exclude_unset=True)
        updated = await orders_service.update_order_admin(db, actor, order, **values)
    except orders_service.OrderError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    return OrderDetailOut.model_validate(updated)


@router.get("/users", response_model=AdminUsersOut)
async def admin_users(
    db: AsyncSession = Depends(get_db),
    q: str = Query("", max_length=120),
) -> AdminUsersOut:
    rows = await users_service.list_users_admin(db, query=q)
    items = [
        AdminUserOut(
            user=UserOut.model_validate(row["user"]),
            balance_credits=row["balance_credits"],
            orders_count=row["orders_count"],
            quota=row["quota"],
        )
        for row in rows
    ]
    return AdminUsersOut(items=items)


@router.patch("/users/{user_id}", response_model=AdminUserOut)
async def update_user(
    user_id: int,
    payload: AdminUserUpdateIn,
    actor: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> AdminUserOut:
    target = await users_service.get_user(db, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    try:
        if payload.role is not None:
            target = await users_service.set_role(db, actor, target, payload.role)
        if payload.is_active is not None:
            target = await users_service.set_active(db, actor, target, payload.is_active)
    except users_service.UserError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error

    balance = await users_service.balance_credits(db, target.id)
    quota = await users_service.quota_info(db, target)
    stats = await users_service.user_stats(db, target.id)
    return AdminUserOut(
        user=UserOut.model_validate(target),
        balance_credits=balance,
        orders_count=stats["orders_total"],
        quota=quota,
    )


@router.post("/users/{user_id}/credits", response_model=CreditsResultOut)
async def grant_credits(
    user_id: int,
    payload: GrantCreditsIn,
    actor: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> CreditsResultOut:
    target = await users_service.get_user(db, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    try:
        balance = await users_service.grant_credits(db, actor, target, payload.delta, payload.reason)
    except users_service.UserError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    return CreditsResultOut(user_id=target.id, balance_credits=balance)


@router.post("/users/{user_id}/quota", response_model=QuotaChangeResultOut)
async def adjust_quota(
    user_id: int,
    payload: QuotaAdjustIn,
    actor: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> QuotaChangeResultOut:
    target = await users_service.get_user(db, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    try:
        await users_service.adjust_quota(db, actor, target, payload.delta_g, payload.reason)
    except users_service.UserError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    quota = await users_service.quota_info(db, target)
    return QuotaChangeResultOut(user_id=target.id, remaining=quota["remaining"] if quota else None)
