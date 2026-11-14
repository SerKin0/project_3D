"""Склад материалов, библиотека печатника и общие палитры."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.modules.materials.models import MaterialUpdateIn
from app.modules.materials.orm import MaterialStock, PrinterMaterial
from app.modules.users.orm import User
from app.services import pricing

MATERIAL_ORDER = {code: index for index, code in enumerate(pricing.MATERIALS)}
COLOR_ORDER = {color["code"]: index for index, color in enumerate(pricing.COLORS)}
COLOR_BY_CODE = {color["code"]: color for color in pricing.COLORS}

# Небольшая стартовая полка для демо-печатника: интерфейс сразу показывает
# живую палитру, а не пустое состояние.
DEMO_LIBRARY: tuple[tuple[str, str], ...] = (
    ("PLA", "black"),
    ("PLA", "white"),
    ("PLA", "gray"),
    ("PLA", "red"),
    ("PLA", "blue"),
    ("PLA_PLUS", "black"),
    ("PLA_PLUS", "white"),
    ("SILK_PLA", "gold"),
    ("SILK_PLA", "silver"),
    ("PETG", "black"),
    ("PETG", "transparent"),
    ("PETG", "blue"),
    ("PETG", "red"),
    ("ABS", "black"),
    ("ABS", "white"),
    ("TPU", "black"),
    ("TPU", "red"),
)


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


def _printer_material_payload(row: PrinterMaterial) -> dict:
    color = COLOR_BY_CODE.get(row.color_code)
    return {
        "id": row.id,
        "material": row.material,
        "material_label": pricing.material_label(row.material),
        "color_code": row.color_code,
        "color_label": color["label"] if color else row.color_label,
        "color_hex": color["hex"] if color else row.color_hex,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


def _library_sort_key(row: PrinterMaterial) -> tuple[int, int, int]:
    return (
        MATERIAL_ORDER.get(row.material, 10_000),
        COLOR_ORDER.get(row.color_code, 10_000),
        row.id,
    )


async def list_printer_materials(db: AsyncSession, owner_id: int) -> list[dict]:
    """Личная библиотека печатника в порядке типов и цветов каталога."""
    rows = list(
        (
            await db.execute(
                select(PrinterMaterial).where(PrinterMaterial.owner_id == owner_id)
            )
        )
        .scalars()
        .all()
    )
    rows.sort(key=_library_sort_key)
    return [_printer_material_payload(row) for row in rows]


async def add_printer_material(
    db: AsyncSession, owner_id: int, material: str, color_code: str
) -> dict:
    """Добавить цвет в наличие. Повторный вызов идемпотентен."""
    material = material.strip().upper()
    color_code = color_code.strip().lower()
    if material not in pricing.MATERIALS:
        raise ValueError("Неизвестный тип пластика")
    color = COLOR_BY_CODE.get(color_code)
    if color is None:
        raise ValueError("Неизвестный цвет")

    row = (
        await db.execute(
            select(PrinterMaterial).where(
                PrinterMaterial.owner_id == owner_id,
                PrinterMaterial.material == material,
                PrinterMaterial.color_code == color_code,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        row = PrinterMaterial(
            owner_id=owner_id,
            material=material,
            color_code=color_code,
            color_label=color["label"],
            color_hex=color["hex"],
        )
        db.add(row)
    else:
        row.color_label = color["label"]
        row.color_hex = color["hex"]
    await db.commit()
    await db.refresh(row)
    return _printer_material_payload(row)


async def remove_printer_material(
    db: AsyncSession, owner_id: int, item_id: int
) -> bool:
    row = (
        await db.execute(
            select(PrinterMaterial).where(
                PrinterMaterial.id == item_id,
                PrinterMaterial.owner_id == owner_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        return False
    await db.delete(row)
    await db.commit()
    return True


async def shared_palettes(db: AsyncSession) -> dict[str, list[dict]]:
    """Объединённая палитра всех активных печатников по типам пластика."""
    rows = (
        await db.execute(
            select(
                PrinterMaterial.material,
                PrinterMaterial.color_code,
                func.count(func.distinct(PrinterMaterial.owner_id)).label("printers"),
            )
            .join(User, User.id == PrinterMaterial.owner_id)
            .where(User.is_active.is_(True))
            .group_by(PrinterMaterial.material, PrinterMaterial.color_code)
        )
    ).all()

    palettes: dict[str, list[dict]] = {}
    for material, color_code, printers in rows:
        color = COLOR_BY_CODE.get(color_code)
        if material not in pricing.MATERIALS or color is None:
            continue
        palettes.setdefault(material, []).append(
            {
                "code": color_code,
                "label": color["label"],
                "hex": color["hex"],
                "printers": int(printers or 1),
            }
        )
    for colors in palettes.values():
        colors.sort(key=lambda item: (COLOR_ORDER.get(item["code"], 10_000), item["label"]))
    return palettes


async def color_available(db: AsyncSession, material: str, color_code: str) -> bool:
    """True, если цвет есть в общей палитре типа.

    Пока библиотека типа пуста, разрешаем стандартные цвета каталога — иначе
    новый тип нельзя было бы заказать до заполнения полки.
    """
    codes = set(
        (
            await db.execute(
                select(PrinterMaterial.color_code)
                .join(User, User.id == PrinterMaterial.owner_id)
                .where(
                    PrinterMaterial.material == material,
                    User.is_active.is_(True),
                )
                .distinct()
            )
        )
        .scalars()
        .all()
    )
    return not codes or color_code in codes


async def seed_demo_library(db: AsyncSession, owner_id: int) -> None:
    count = (
        await db.execute(
            select(func.count())
            .select_from(PrinterMaterial)
            .where(PrinterMaterial.owner_id == owner_id)
        )
    ).scalar_one()
    if count:
        return
    for material, color_code in DEMO_LIBRARY:
        color = COLOR_BY_CODE.get(color_code)
        if color is None:
            continue
        db.add(
            PrinterMaterial(
                owner_id=owner_id,
                material=material,
                color_code=color_code,
                color_label=color["label"],
                color_hex=color["hex"],
            )
        )
    await db.commit()


def catalog_payload(
    materials: list[dict], palettes: dict[str, list[dict]] | None = None
) -> dict:
    payload = pricing.catalog(materials)
    payload["palettes"] = palettes or {}
    payload["machine_hour_rub"] = float(settings.machine_hour_rub)
    return payload
