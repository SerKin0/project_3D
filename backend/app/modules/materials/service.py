"""Чтение и корректировка склада материалов."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.modules.materials.models import MaterialUpdateIn
from app.modules.materials.orm import MaterialStock
from app.services import pricing


def _stock_status(stock_g: int) -> str:
    if stock_g <= 0:
        return "out"
    if stock_g < 500:
        return "low"
    return "in_stock"


def _blank_row(code: str) -> MaterialStock:
    base = pricing.MATERIALS[code]
    return MaterialStock(
        code=code,
        vendor=str(base.get("vendor", "")),
        stock_g=int(base.get("stock_g", 0)),
        price_per_kg_rub=float(base.get("price_per_kg_rub", 1000.0)),
        nozzle_temp_c=base.get("nozzle_temp_c"),
        bed_temp_c=base.get("bed_temp_c"),
        chamber_required=bool(base.get("chamber_required", False)),
        drying=str(base.get("drying", "")),
        notes="",
    )


async def seed_defaults(db: AsyncSession) -> None:
    """Создать складские карточки для всех материалов каталога."""
    existing = {
        row.code
        for row in (await db.execute(select(MaterialStock))).scalars().all()
    }
    changed = False
    for code in pricing.MATERIALS:
        if code not in existing:
            db.add(_blank_row(code))
            changed = True
    if changed:
        await db.commit()


async def _rows(db: AsyncSession) -> dict[str, MaterialStock]:
    result = {}
    for row in (await db.execute(select(MaterialStock))).scalars().all():
        result[row.code] = row
    return result


def _merge(code: str, row: MaterialStock | None) -> dict:
    base = dict(pricing.MATERIALS[code])
    if row is not None:
        stock_g = int(row.stock_g or 0)
        base.update(
            {
                "vendor": row.vendor,
                "stock_g": stock_g,
                "price_per_kg_rub": float(row.price_per_kg_rub),
                "nozzle_temp_c": row.nozzle_temp_c,
                "bed_temp_c": row.bed_temp_c,
                "chamber_required": bool(row.chamber_required),
                "drying": row.drying,
                "notes": row.notes,
            }
        )
    else:
        stock_g = int(base.get("stock_g", 0))
    base["stock_g"] = max(0, stock_g)
    base["in_stock"] = stock_g > 0
    base["stock_status"] = _stock_status(stock_g)
    return base


async def list_materials(db: AsyncSession) -> list[dict]:
    rows = await _rows(db)
    return [_merge(code, rows.get(code)) for code in pricing.MATERIALS]


async def price_map(db: AsyncSession) -> dict[str, float]:
    rows = await _rows(db)
    return {
        code: float(rows[code].price_per_kg_rub)
        if code in rows
        else float(pricing.MATERIALS[code]["price_per_kg_rub"])
        for code in pricing.MATERIALS
    }


async def get_material(db: AsyncSession, code: str) -> dict | None:
    if code not in pricing.MATERIALS:
        return None
    row = (await db.execute(select(MaterialStock).where(MaterialStock.code == code))).scalar_one_or_none()
    return _merge(code, row)


async def _stock_row(db: AsyncSession, code: str) -> MaterialStock:
    row = (await db.execute(select(MaterialStock).where(MaterialStock.code == code))).scalar_one_or_none()
    if row is None:
        row = _blank_row(code)
        db.add(row)
        await db.flush()
    return row


async def bump_stock(db: AsyncSession, code: str, delta_g: int) -> None:
    """Изменить остаток без commit — вызывающий управляет транзакцией."""
    if code not in pricing.MATERIALS:
        return
    row = await _stock_row(db, code)
    row.stock_g = max(0, int(row.stock_g or 0) + int(delta_g))


async def update_material(db: AsyncSession, code: str, payload: MaterialUpdateIn) -> dict:
    if code not in pricing.MATERIALS:
        raise ValueError("Неизвестный материал")
    row = await _stock_row(db, code)
    values = payload.model_dump(exclude_unset=True)
    for field, value in values.items():
        if value is not None:
            setattr(row, field, value)
    await db.commit()
    await db.refresh(row)
    return _merge(code, row)


async def adjust_stock(db: AsyncSession, code: str, delta_g: int) -> dict | None:
    if code not in pricing.MATERIALS:
        return None
    row = await _stock_row(db, code)
    row.stock_g = max(0, int(row.stock_g or 0) + int(delta_g))
    await db.commit()
    await db.refresh(row)
    return _merge(code, row)


def catalog_payload(materials: list[dict]) -> dict:
    payload = pricing.catalog(materials)
    payload["machine_hour_rub"] = float(settings.machine_hour_rub)
    return payload
