"""Бизнес-логика катушек: приём, обмен на кредиты, списание под заказ."""

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.materials import service as materials_service
from app.modules.spools.models import SpoolCreateIn
from app.modules.spools.orm import Spool
from app.modules.users import service as users_service
from app.modules.users.orm import User
from app.services import pricing


class SpoolError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def spool_payload(spool: Spool) -> dict:
    rub, credits = pricing.spool_value(spool.weight_g, spool.price_per_kg_rub)
    return {
        "id": spool.id,
        "user": spool.user,
        "material": spool.material,
        "weight_g": spool.weight_g,
        "remaining_g": round(float(spool.remaining_g or 0), 1),
        "price_per_kg_rub": float(spool.price_per_kg_rub),
        "value_rub": rub,
        "value_credits": credits,
        "mode": spool.mode,
        "status": spool.status,
        "credits_issued": int(spool.credits_issued or 0),
        "note": spool.note,
        "created_at": spool.created_at,
        "accepted_at": spool.accepted_at,
    }


async def create_spool(db: AsyncSession, user: User, payload: SpoolCreateIn) -> Spool:
    if payload.material not in pricing.MATERIALS:
        raise SpoolError("Неизвестный материал", 422)
    prices = await materials_service.price_map(db)
    price = float(payload.price_per_kg_rub or prices.get(payload.material, 1000.0))
    spool = Spool(
        user_id=user.id,
        material=payload.material,
        weight_g=int(payload.weight_g),
        remaining_g=0.0,
        price_per_kg_rub=price,
        mode=payload.mode,
        status=Spool.STATUS_OFFERED,
        credits_issued=0,
        note=payload.note.strip()[:500],
        created_by=user.id,
    )
    db.add(spool)
    await db.commit()
    await db.refresh(spool)
    return spool


async def get_spool(db: AsyncSession, spool_id: int) -> Spool | None:
    return await db.get(Spool, spool_id)


async def list_mine(db: AsyncSession, user_id: int) -> list[Spool]:
    stmt = select(Spool).where(Spool.user_id == user_id).order_by(Spool.id.desc())
    return list((await db.execute(stmt)).scalars().all())


async def list_all(db: AsyncSession, status: str | None = None) -> list[Spool]:
    stmt = select(Spool)
    if status:
        if status not in Spool.STATUSES:
            raise SpoolError("Неизвестный статус катушки", 422)
        stmt = stmt.where(Spool.status == status)
    stmt = stmt.order_by(Spool.id.desc()).limit(200)
    return list((await db.execute(stmt)).scalars().all())


async def available_for_order(db: AsyncSession, user: User, material: str) -> list[Spool]:
    stmt = (
        select(Spool)
        .where(
            Spool.user_id == user.id,
            Spool.material == material,
            Spool.mode == Spool.MODE_PRINT,
            Spool.status == Spool.STATUS_ACCEPTED,
        )
        .order_by(Spool.id)
    )
    return [spool for spool in (await db.execute(stmt)).scalars().all() if float(spool.remaining_g or 0) > 0]


async def cancel_offered(db: AsyncSession, user: User, spool: Spool) -> Spool:
    if spool.user_id != user.id:
        raise SpoolError("Катушка принадлежит другому пользователю", 403)
    if spool.status != Spool.STATUS_OFFERED:
        raise SpoolError("Отменить можно только непринятую катушку", 409)
    spool.status = Spool.STATUS_CANCELLED
    await db.commit()
    await db.refresh(spool)
    return spool


async def accept(db: AsyncSession, actor: User, spool: Spool) -> Spool:
    if not (actor.is_admin or actor.is_printer):
        raise SpoolError("Недостаточно прав", 403)
    if spool.status != Spool.STATUS_OFFERED:
        raise SpoolError("Катушка уже обработана", 409)

    if spool.mode == Spool.MODE_CREDITS:
        rub, credits = pricing.spool_value(spool.weight_g, spool.price_per_kg_rub)
        if credits <= 0:
            raise SpoolError("Не удалось оценить катушку", 422)
        spool.credits_issued = credits
        spool.remaining_g = 0.0
        await users_service.add_credits(
            db,
            spool.user_id,
            credits,
            f"Катушка {spool.material}: {spool.weight_g} г по {int(spool.price_per_kg_rub)} ₽/кг (≈{int(rub)} ₽)",
            created_by=actor.id,
        )
        # Пластик переходит в фонд мастерской.
        await materials_service.bump_stock(db, spool.material, spool.weight_g)
    else:
        spool.remaining_g = float(spool.weight_g)
        spool.credits_issued = 0

    spool.status = Spool.STATUS_ACCEPTED
    spool.accepted_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(spool)
    return spool


async def decline(db: AsyncSession, actor: User, spool: Spool, reason: str) -> Spool:
    if not (actor.is_admin or actor.is_printer):
        raise SpoolError("Недостаточно прав", 403)
    if spool.status != Spool.STATUS_OFFERED:
        raise SpoolError("Катушка уже обработана", 409)
    spool.status = Spool.STATUS_DECLINED
    spool.note = (reason or "Катушка не принята").strip()[:500]
    await db.commit()
    await db.refresh(spool)
    return spool


async def get_for_order(db: AsyncSession, user: User, spool_id: int, material: str, weight_g: float) -> Spool:
    spool = await get_spool(db, spool_id)
    if spool is None or spool.user_id != user.id:
        raise SpoolError("Катушка не найдена", 404)
    if spool.mode != Spool.MODE_PRINT:
        raise SpoolError("Эта катушка обменяна на кредиты и не может быть использована для печати", 409)
    if spool.status != Spool.STATUS_ACCEPTED:
        raise SpoolError("Катушка ещё не принята мастерской", 409)
    if spool.material != material:
        raise SpoolError(f"Катушка из {pricing.material_label(spool.material)}, а заказ из {pricing.material_label(material)}", 422)
    if float(spool.remaining_g or 0) + 0.05 < weight_g:
        raise SpoolError(
            f"В катушке осталось {round(float(spool.remaining_g or 0), 1)} г, а нужно {round(weight_g, 1)} г",
            409,
        )
    return spool


async def reserve_for_order(db: AsyncSession, spool: Spool, weight_g: float) -> None:
    spool.remaining_g = round(max(0.0, float(spool.remaining_g or 0) - weight_g), 1)


async def release_for_order(db: AsyncSession, spool: Spool, weight_g: float) -> None:
    spool.remaining_g = round(min(float(spool.weight_g), float(spool.remaining_g or 0) + weight_g), 1)
