"""Бизнес-логика заявок: расчёт, создание, статусы, мастерская."""

from datetime import date, datetime, timezone
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.files.orm import StoredFile
from app.modules.materials import service as materials_service
from app.modules.orders.models import OrderCreateIn, OrderDraftIn
from app.modules.orders.orm import Order, OrderEvent
from app.modules.printers.orm import Printer
from app.modules.spools import service as spools_service
from app.modules.spools.orm import Spool
from app.modules.users.orm import User
from app.services import pricing


class OrderError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


_UNSET = object()

DECLINE_REASONS: dict[str, str] = {
    "too_large": "Модель не проходит по габаритам принтера",
    "too_complex": "Слишком сложная модель или много поддержек",
    "material_missing": "Нет нужного материала",
    "queue_full": "Нет свободного времени в очереди",
    "equipment": "Принтер неисправен или на обслуживании",
    "other": "Другая причина",
}


def _order_options():
    return (
        selectinload(Order.files),
        selectinload(Order.events).selectinload(OrderEvent.author),
        selectinload(Order.user),
        selectinload(Order.printer),
        selectinload(Order.spool).selectinload(Spool.user),
    )


async def _active_printers(db: AsyncSession) -> list[Printer]:
    stmt = select(Printer).where(Printer.is_active.is_(True)).order_by(Printer.id)
    return list((await db.execute(stmt)).scalars().all())


async def load_files(db: AsyncSession, user: User, file_ids: list[int], *, require: bool = True) -> list[StoredFile]:
    unique_ids = list(dict.fromkeys(file_ids))
    if not unique_ids:
        if require:
            raise OrderError("Прикрепите хотя бы один файл .stl, .obj или .3mf", 422)
        return []
    if len(unique_ids) > 30:
        raise OrderError("В одной заявке может быть не больше 30 файлов", 422)

    stmt = select(StoredFile).where(
        StoredFile.user_id == user.id,
        StoredFile.id.in_(unique_ids),
        StoredFile.order_id.is_(None),
    )
    rows = list((await db.execute(stmt)).scalars().all())
    by_id = {row.id: row for row in rows}
    missing = [str(file_id) for file_id in unique_ids if file_id not in by_id]
    if missing:
        raise OrderError(f"Файлы не найдены или уже прикреплены к заявке: {', '.join(missing)}", 404)
    return [by_id[file_id] for file_id in unique_ids]


def _fits(bbox: list[float] | None, printer: Printer) -> bool:
    if not bbox or len(bbox) != 3:
        return True
    part = sorted(float(value) for value in bbox)
    build = sorted([printer.build_x, printer.build_y, printer.build_z])
    return all(part[index] <= build[index] + 0.5 for index in range(3))


def _dims(bbox: list[float]) -> str:
    return "×".join(f"{float(value):.1f}".rstrip("0").rstrip(".") for value in bbox)


def _normalize_hex(value: str) -> str | None:
    raw = (value or "").strip().lstrip("#")
    if len(raw) not in (6, 8):
        return None
    try:
        int(raw[:6], 16)
    except ValueError:
        return None
    return f"#{raw[:6].lower()}"


def _file_color_hexes(file: StoredFile) -> set[str]:
    colors = file.colors if isinstance(file.colors, list) else []
    result: set[str] = set()
    for item in colors:
        if not isinstance(item, dict):
            continue
        value = _normalize_hex(str(item.get("hex", "")))
        if value:
            result.add(value)
    return result


def _resolve_color_map(files: list[StoredFile], entries: list) -> list[dict]:
    by_id = {file.id: file for file in files}
    result: list[dict] = []
    seen: set[tuple[int, str]] = set()
    for entry in entries:
        file = by_id.get(entry.file_id)
        if file is None:
            raise OrderError("Цвет модели относится к файлу, которого нет в заявке", 422)
        hex_value = _normalize_hex(entry.hex)
        if hex_value is None:
            raise OrderError("Некорректный цвет модели в раскладке", 422)
        if hex_value not in _file_color_hexes(file):
            raise OrderError(f"В файле «{file.orig_filename}» нет цвета {hex_value}", 422)
        color = entry.color.strip().lower()
        key = (file.id, hex_value)
        if key in seen:
            continue
        seen.add(key)
        result.append({"file_id": file.id, "hex": hex_value, "color": color})
    return result


async def _resolve_file_materials(
    db: AsyncSession,
    files: list[StoredFile],
    payload: OrderDraftIn,
    *,
    own_material: bool = False,
) -> dict[int, dict[str, str]]:
    """Материал и цвет для каждой модели: из ``file_materials`` или дефолт заказа."""
    by_id = {file.id: file for file in files}
    result: dict[int, dict[str, str]] = {}
    for item in payload.file_materials:
        file = by_id.get(item.file_id)
        if file is None:
            raise OrderError("Материал модели относится к файлу, которого нет в заявке", 422)
        material = item.material.strip().upper()
        color = item.color.strip().lower()
        if material not in pricing.MATERIALS:
            raise OrderError(f"Неизвестный материал «{item.material}»", 422)
        if not own_material and not await materials_service.color_available(db, material, color):
            raise OrderError(
                f"Цвет «{pricing.color_label(color)}» для {pricing.material_label(material)} "
                "не заявлен в палитре мастерской",
                422,
            )
        result[file.id] = {"material": material, "color": color}

    default_material = payload.material.strip().upper()
    default_color = payload.color.strip().lower()
    if default_material not in pricing.MATERIALS:
        raise OrderError(f"Неизвестный материал «{payload.material}»", 422)
    if not own_material and not await materials_service.color_available(
        db, default_material, default_color
    ):
        raise OrderError(
            f"Цвет «{pricing.color_label(default_color)}» для "
            f"{pricing.material_label(default_material)} не заявлен в палитре мастерской",
            422,
        )
    for file in files:
        if file.id not in result:
            result[file.id] = {"material": default_material, "color": default_color}
    return result


async def _ensure_colors_available(
    db: AsyncSession,
    assignments: dict[int, dict[str, str]],
    color_map: list[dict],
    *,
    own_material: bool,
) -> None:
    if own_material:
        return
    for assignment in assignments.values():
        if not await materials_service.color_available(
            db, assignment["material"], assignment["color"]
        ):
            raise OrderError(
                f"Цвет «{pricing.color_label(assignment['color'])}» для "
                f"{pricing.material_label(assignment['material'])} не заявлен в палитре мастерской",
                422,
            )
    for item in color_map:
        assignment = assignments[item["file_id"]]
        if not await materials_service.color_available(
            db, assignment["material"], item["color"]
        ):
            raise OrderError(
                f"Цвет «{pricing.color_label(item['color'])}» для "
                f"{pricing.material_label(assignment['material'])} не заявлен в палитре мастерской",
                422,
            )


def _resolve_file_settings(files: list[StoredFile], payload: OrderDraftIn) -> dict[int, dict]:
    if payload.quality not in pricing.QUALITIES:
        raise OrderError("Неизвестное качество печати", 422)
    defaults = {
        "quality": payload.quality,
        "infill_pct": max(5, min(100, int(payload.infill_pct))),
        "postprocessing": [
            code for code in payload.postprocessing if code in pricing.POSTPROCESSING
        ],
    }
    by_id = {file.id: file for file in files}
    result: dict[int, dict] = {}
    for entry in payload.file_settings:
        file = by_id.get(entry.file_id)
        if file is None:
            raise OrderError("Настройки относятся к файлу, которого нет в заявке", 422)
        if entry.quality not in pricing.QUALITIES:
            raise OrderError("Неизвестное качество печати", 422)
        result[file.id] = {
            "quality": entry.quality,
            "infill_pct": max(5, min(100, int(entry.infill_pct))),
            "postprocessing": [
                code for code in entry.postprocessing if code in pricing.POSTPROCESSING
            ],
        }
    for file in files:
        if file.id not in result:
            result[file.id] = {
                **defaults,
                "postprocessing": list(defaults["postprocessing"]),
            }
    return result


def _order_materials(files: list[StoredFile], assignments: dict[int, dict[str, str]]) -> set[str]:
    return {assignments[file.id]["material"] for file in files}


def _file_parts(file: StoredFile) -> list[dict]:
    parts = file.parts if isinstance(file.parts, list) else []
    return [part for part in parts if isinstance(part, dict) and part.get("id")]


def _requested_quantity(payload: OrderDraftIn, file_id: int) -> int:
    if payload.quantities:
        for raw_id, value in zip(payload.file_ids, payload.quantities):
            if int(raw_id) == file_id:
                return max(1, min(50, int(value)))
    return max(1, min(50, int(payload.quantity)))


def _part_volume(file: StoredFile, part_id: str) -> float | None:
    for part in _file_parts(file):
        if str(part.get("id")) != part_id:
            continue
        value = part.get("volume_mm3")
        if isinstance(value, (int, float)) and float(value) > 0:
            return float(value)
        return None
    return None


async def _resolve_file_parts(
    db: AsyncSession,
    files: list[StoredFile],
    payload: OrderDraftIn,
    assignments: dict[int, dict[str, str]],
    *,
    own_material: bool = False,
) -> list[dict]:
    """Выбранные детали 3MF. Файл без явного выбора печатается целиком по деталям."""
    by_id = {file.id: file for file in files}
    grouped: dict[int, list[dict]] = {}
    seen: set[tuple[int, str]] = set()
    seen_files: set[int] = set()

    for entry in payload.file_parts:
        file = by_id.get(entry.file_id)
        if file is None:
            raise OrderError("Деталь относится к файлу, которого нет в заявке", 422)
        parts = _file_parts(file)
        if not parts:
            raise OrderError(f"У файла «{file.orig_filename}» нет деталей", 422)
        known = {str(part["id"]): part for part in parts}
        part = known.get(entry.part_id)
        if part is None:
            raise OrderError(f"Деталь «{entry.part_id}» не найдена в «{file.orig_filename}»", 422)
        seen_files.add(file.id)
        if not entry.enabled:
            continue
        material = entry.material.strip().upper()
        color = entry.color.strip().lower()
        if material not in pricing.MATERIALS:
            raise OrderError(f"Неизвестный материал «{entry.material}»", 422)
        if not own_material and not await materials_service.color_available(db, material, color):
            raise OrderError(
                f"Цвет «{pricing.color_label(color)}» для {pricing.material_label(material)} "
                "не заявлен в палитре мастерской",
                422,
            )
        key = (file.id, entry.part_id)
        if key in seen:
            continue
        seen.add(key)
        grouped.setdefault(file.id, []).append(
            {
                "file_id": file.id,
                "part_id": entry.part_id,
                "name": str(part.get("name") or ""),
                "material": material,
                "color": color,
                "quantity": max(1, min(50, int(entry.quantity))),
            }
        )

    for file in files:
        if file.id in seen_files:
            continue
        parts = _file_parts(file)
        if not parts:
            continue
        assignment = assignments[file.id]
        quantity = _requested_quantity(payload, file.id)
        for part in parts:
            grouped.setdefault(file.id, []).append(
                {
                    "file_id": file.id,
                    "part_id": str(part["id"]),
                    "name": str(part.get("name") or ""),
                    "material": assignment["material"],
                    "color": assignment["color"],
                    "quantity": quantity,
                }
            )

    result: list[dict] = []
    for file in files:
        result.extend(grouped.get(file.id, []))
    return result


def printer_fits(
    printers: list[Printer], files: list[StoredFile], materials: set[str]
) -> list[dict]:
    """Для каждой карточки принтера: подходит ли материал и габариты."""
    result = []
    for printer in printers:
        reasons: list[str] = []
        for material in sorted(materials):
            if material not in (printer.materials or []):
                reasons.append(f"Нет материала {pricing.material_label(material)}")
        material_ok = all(material in (printer.materials or []) for material in materials)
        size_ok = True
        for file in files:
            if file.bbox and not _fits(file.bbox, printer):
                size_ok = False
                reasons.append(f"«{file.orig_filename}» ({_dims(file.bbox)} мм) не помещается")
        result.append(
            {
                "id": printer.id,
                "fits": material_ok and size_ok,
                "material_ok": material_ok,
                "reasons": reasons,
            }
        )
    return result


def _fit_warnings(
    printers: list[Printer],
    files: list[StoredFile],
    materials: set[str],
    printer_id: int | None,
) -> list[str]:
    warnings: list[str] = []
    fits = {item["id"]: item for item in printer_fits(printers, files, materials)}

    if printer_id is not None:
        selected = next((printer for printer in printers if printer.id == printer_id), None)
        if selected is None:
            raise OrderError("Принтер не найден или отключён", 404)
        info = fits.get(selected.id)
        if info:
            for reason in info["reasons"]:
                warnings.append(f"«{selected.name}»: {reason}.")
    else:
        capable = [printer for printer in printers if all(m in (printer.materials or []) for m in materials)]
        if not printers:
            warnings.append("Парк принтеров не настроен: оператор подберёт оборудование.")
        elif not capable:
            labels = ", ".join(sorted(pricing.material_label(m) for m in materials))
            warnings.append(f"Сейчас нет активного принтера с материалом {labels}.")
        else:
            for file in files:
                if file.bbox and not any(_fits(file.bbox, printer) for printer in capable):
                    warnings.append(
                        f"«{file.orig_filename}» ({_dims(file.bbox)} мм) не помещается ни в один принтер "
                        "с этим материалом: потребуется масштаб или разбиение."
                    )

    for file in files:
        if file.bbox and max(file.bbox) > 1000:
            warnings.append(
                f"«{file.orig_filename}»: габариты {_dims(file.bbox)} мм выглядят подозрительно. "
                "возможно, модель в дюймах или метрах."
            )
        if file.watertight is False:
            warnings.append(f"«{file.orig_filename}»: меш не замкнут, объём и вес могут быть неточными.")
        if file.parse_error:
            warnings.append(f"«{file.orig_filename}»: {file.parse_error}.")
    return list(dict.fromkeys(warnings))


def _decide_billing(
    weight_g: float | None,
    *,
    own_material: bool,
    spool_ok: bool,
) -> str:
    """Оплата всегда идёт напрямую печатнику; billing отмечает только свою катушку."""
    if weight_g is None:
        return "manual"
    if own_material and spool_ok:
        return "spool"
    return "manual"


async def build_quote(
    db: AsyncSession,
    user: User,
    payload: OrderDraftIn,
    *,
    files: list[StoredFile] | None = None,
) -> dict:
    if files is None:
        files = await load_files(db, user, payload.file_ids, require=False)

    own_material = payload.spool_id is not None
    assignments = await _resolve_file_materials(
        db, files, payload, own_material=own_material
    )
    color_map = _resolve_color_map(files, payload.color_map) if payload.color_map else []
    await _ensure_colors_available(db, assignments, color_map, own_material=own_material)
    part_map = await _resolve_file_parts(
        db, files, payload, assignments, own_material=own_material
    )
    file_settings = _resolve_file_settings(files, payload)

    part_file_ids = {file.id for file in files if _file_parts(file)}
    materials = {part["material"] for part in part_map}
    for file in files:
        if file.id not in part_file_ids:
            materials.add(assignments[file.id]["material"])
    if own_material and len(materials) > 1:
        raise OrderError("Своя катушка применима только к заказу из одного материала", 422)

    quantities_by_id: dict[int, int] = {}
    if payload.quantities:
        for file_id, value in zip(payload.file_ids, payload.quantities):
            quantities_by_id.setdefault(int(file_id), max(1, min(50, int(value))))

    files_by_id = {file.id: file for file in files}
    units = []
    for part in part_map:
        file = files_by_id.get(part["file_id"])
        if file is None:
            continue
        settings = file_settings[file.id]
        units.append(
            {
                "file_id": file.id,
                "part_id": part["part_id"],
                "volume_mm3": _part_volume(file, part["part_id"]),
                "material": part["material"],
                "quantity": part["quantity"],
                "quality": settings["quality"],
                "infill_pct": settings["infill_pct"],
                "postprocessing": settings["postprocessing"],
            }
        )
    for file in files:
        if file.id in part_file_ids:
            continue
        quantity = quantities_by_id.get(file.id, payload.quantity)
        assignment = assignments[file.id]
        settings = file_settings[file.id]
        units.append(
            {
                "file_id": file.id,
                "part_id": None,
                "volume_mm3": file.volume_mm3,
                "material": assignment["material"],
                "quantity": max(1, min(50, int(quantity))),
                "quality": settings["quality"],
                "infill_pct": settings["infill_pct"],
                "postprocessing": settings["postprocessing"],
            }
        )

    file_quantities: list[int] = [
        max(1, min(50, int(quantities_by_id.get(file.id, payload.quantity)))) for file in files
    ]

    prices = await materials_service.price_map(db)
    printers = await _active_printers(db)
    hourly_rates = [printer.hour_cost_rub for printer in printers if printer.hour_cost_rub > 0]
    machine_hour_rub: float | None = None
    selected_printer = (
        next((printer for printer in printers if printer.id == payload.printer_id), None)
        if payload.printer_id is not None
        else None
    )
    if selected_printer is not None and selected_printer.hour_cost_rub > 0:
        machine_hour_rub = selected_printer.hour_cost_rub
    elif hourly_rates:
        machine_hour_rub = sum(hourly_rates) / len(hourly_rates)
    try:
        base = pricing.compute_quote(
            units,
            payload.quality,
            payload.infill_pct,
            payload.postprocessing,
            own_material=own_material,
            price_per_kg=prices,
            machine_hour_rub=machine_hour_rub,
        )
    except ValueError as error:
        raise OrderError(str(error), 422) from error

    file_costs: list[dict] = []
    for file in files:
        indexes = [index for index, unit in enumerate(units) if unit["file_id"] == file.id]
        weight = 0.0
        price = 0
        known_weight = True
        for index in indexes:
            item = base["items"][index]
            if item["weight_g"] is None:
                known_weight = False
            else:
                weight += float(item["weight_g"])
            price += int(item["price_rub"])
        assignment = assignments[file.id]
        settings = file_settings[file.id]
        file_costs.append(
            {
                "file_id": file.id,
                "name": file.orig_filename,
                "material": assignment["material"],
                "color": assignment["color"],
                "quality": settings["quality"],
                "infill_pct": settings["infill_pct"],
                "postprocessing": settings["postprocessing"],
                "quantity": max(
                    1, min(50, int(quantities_by_id.get(file.id, payload.quantity)))
                ),
                "weight_g": round(weight, 1) if known_weight and indexes else None,
                "price_rub": price,
            }
        )

    fits = printer_fits(printers, files, materials)

    warnings = list(base["warnings"])
    if files and not units:
        warnings = [item for item in warnings if "Не прикреплено" not in item]
        warnings.insert(0, "Все детали исключены из печати: отметьте хотя бы одну.")
    warnings.extend(_fit_warnings(printers, files, materials, payload.printer_id))

    multicolor_files = [file for file in files if file.multicolor]
    if len(color_map) > 1:
        warnings.append("Многоцветная печать: печатник может добавить время на смену цвета.")
    if color_map:
        for file in multicolor_files:
            mapped = {item["hex"] for item in color_map if item["file_id"] == file.id}
            if len(mapped) < len(_file_color_hexes(file)):
                warnings.append(f"«{file.orig_filename}»: распределены не все цвета модели.")
                break
    for file in files:
        if file.plates and file.plates > 1:
            warnings.append(f"«{file.orig_filename}»: {file.plates} столов, печать несколькими партиями.")
        parts = _file_parts(file)
        if not parts:
            continue
        selected = [part for part in part_map if part["file_id"] == file.id]
        if not selected:
            warnings.append(f"«{file.orig_filename}»: все детали исключены из печати.")
        elif len(selected) < len(parts):
            warnings.append(
                f"«{file.orig_filename}»: напечатать {len(selected)} из {len(parts)} деталей."
            )

    spool: Spool | None = None
    spool_material = next(iter(materials)) if materials else payload.material
    if payload.spool_id is not None:
        if base["weight_g"] is None:
            warnings.append("Вес пока неизвестен: катушку нельзя зарезервировать до анализа модели.")
        else:
            try:
                spool = await spools_service.get_for_order(
                    db, user, payload.spool_id, spool_material, float(base["weight_g"])
                )
            except spools_service.SpoolError as error:
                raise OrderError(error.message, error.status_code) from error

    billing = _decide_billing(
        base["weight_g"],
        own_material=own_material,
        spool_ok=spool is not None,
    )

    return {
        "weight_g": base["weight_g"],
        "price_rub": int(base["price_rub"]),
        "material_rub": base["material_rub"],
        "machine_rub": base["machine_rub"],
        "postprocessing_rub": base["postprocessing_rub"],
        "print_minutes": base["print_minutes"],
        "billing": billing,
        "own_material": own_material,
        "spool_id": payload.spool_id,
        "warnings": warnings,
        "breakdown": base["breakdown"],
        "printer_fits": fits,
        "files_count": len(files),
        "infill_pct": base["infill_pct"],
        "quantity": base["quantity"],
        "quantities": base["quantities"],
        "postprocessing": base["postprocessing"],
        "can_place": bool(files),
        "color_map": color_map,
        "multicolor": len(color_map) > 1,
        "part_map": part_map,
        "file_costs": file_costs,
        "file_settings": [
            {"file_id": file.id, **file_settings[file.id]} for file in files
        ],
        "file_quantities": file_quantities,
    }


async def create_order(db: AsyncSession, user: User, payload: OrderCreateIn) -> Order:
    if payload.deadline and payload.deadline < date.today():
        raise OrderError("Дедлайн уже прошёл. Выберите другую дату", 422)

    files = await load_files(db, user, payload.file_ids, require=True)
    quote = await build_quote(db, user, payload, files=files)
    assignments = await _resolve_file_materials(
        db, files, payload, own_material=payload.spool_id is not None
    )
    part_map = await _resolve_file_parts(
        db, files, payload, assignments, own_material=payload.spool_id is not None
    )
    part_file_ids = {file.id for file in files if _file_parts(file)}
    has_whole_files = any(file.id not in part_file_ids for file in files)
    if part_file_ids and not part_map and not has_whole_files:
        raise OrderError("Все детали исключены из печати: отметьте хотя бы одну.", 422)
    if payload.spool_id is not None and quote["weight_g"] is None:
        raise OrderError(
            "Не удалось определить вес модели: катушку нельзя применить. "
            "Загрузите другой файл или оформите заказ без катушки.",
            422,
        )

    title = payload.title.strip()
    if not title:
        stem = Path(files[0].orig_filename).stem
        title = stem if len(files) == 1 else f"{stem} и ещё {len(files) - 1}"

    part_file_ids = {file.id for file in files if _file_parts(file)}
    materials = {part["material"] for part in part_map}
    for file in files:
        if file.id not in part_file_ids:
            materials.add(assignments[file.id]["material"])
    spool: Spool | None = None
    spool_material = next(iter(materials)) if materials else payload.material
    if payload.spool_id is not None and quote["weight_g"] is not None:
        try:
            spool = await spools_service.get_for_order(
                db, user, payload.spool_id, spool_material, float(quote["weight_g"])
            )
        except spools_service.SpoolError as error:
            raise OrderError(error.message, error.status_code) from error
        await spools_service.reserve_for_order(db, spool, float(quote["weight_g"]))

    primary = (
        {"material": part_map[0]["material"], "color": part_map[0]["color"]}
        if part_map
        else assignments[files[0].id]
    )
    summary_color = quote["color_map"][0]["color"] if quote["color_map"] else primary["color"]

    per_file_quantities = quote.get("file_quantities") or [quote["quantity"]] * len(files)
    order_quantity = max(1, sum(max(1, int(value)) for value in per_file_quantities))
    settings_by_id = {
        int(entry["file_id"]): entry for entry in quote.get("file_settings", [])
    }
    first_settings = settings_by_id.get(
        files[0].id,
        {
            "quality": payload.quality,
            "infill_pct": quote["infill_pct"],
            "postprocessing": quote["postprocessing"],
        },
    )
    order = Order(
        user_id=user.id,
        printer_id=payload.printer_id,
        title=title[:255],
        comment=payload.comment.strip()[:4000],
        material=primary["material"],
        color=summary_color,
        color_map=quote["color_map"],
        part_map=part_map,
        quality=first_settings["quality"],
        infill_pct=first_settings["infill_pct"],
        quantity=order_quantity,
        postprocessing=list(first_settings["postprocessing"]),
        status=Order.STATUS_NEW,
        billing=quote["billing"],
        weight_g=quote["weight_g"],
        price_rub=quote["price_rub"],
        print_minutes=quote["print_minutes"],
        deadline=payload.deadline,
        spool_id=spool.id if spool else None,
    )
    db.add(order)
    await db.flush()

    for file, file_quantity in zip(files, per_file_quantities):
        assignment = assignments[file.id]
        settings = settings_by_id.get(file.id, first_settings)
        selected_parts = [part for part in part_map if part["file_id"] == file.id]
        file.order_id = order.id
        file.quantity = max(1, int(file_quantity))
        file.quality = settings["quality"]
        file.infill_pct = settings["infill_pct"]
        file.postprocessing = list(settings["postprocessing"])
        if selected_parts:
            file.material = selected_parts[0]["material"]
            mapped_color = next(
                (
                    entry["color"]
                    for entry in quote["color_map"]
                    if entry["file_id"] == file.id
                ),
                None,
            )
            file.color = mapped_color or selected_parts[0]["color"]
        else:
            file.material = assignment["material"]
            file.color = assignment["color"]

    note = "Заявка создана"
    if spool is not None:
        note += f" · материал заказчика: катушка #{spool.id}, {quote['weight_g']} г"
    if quote["multicolor"]:
        note += f" · многоцветная печать, цветов: {len(quote['color_map'])}"
    db.add(OrderEvent(order_id=order.id, status=Order.STATUS_NEW, note=note, created_by=user.id))
    await db.commit()
    return await get_order(db, order.id, user)


async def get_order(db: AsyncSession, order_id: int, user: User) -> Order:
    stmt = (
        select(Order)
        .where(Order.id == order_id)
        .options(*_order_options())
        .execution_options(populate_existing=True)
    )
    order = (await db.execute(stmt)).scalar_one_or_none()
    if order is None or (
        order.user_id != user.id and not user.is_admin and not user.is_printer
    ):
        raise OrderError("Заявка не найдена", 404)
    return order


async def list_orders(
    db: AsyncSession,
    user: User,
    *,
    status: str | None = None,
    scope: str = "mine",
    limit: int = 100,
    offset: int = 0,
) -> list[Order]:
    stmt = select(Order).options(*_order_options())
    if scope == "queue" and user.is_printer:
        stmt = stmt.where(Order.status.in_((Order.STATUS_NEW, Order.STATUS_ACCEPTED, Order.STATUS_PRINTING)))
    elif scope != "all" or not user.is_admin:
        stmt = stmt.where(Order.user_id == user.id)
    if status:
        if status not in Order.STATUSES:
            raise OrderError("Неизвестный статус", 422)
        stmt = stmt.where(Order.status == status)
    stmt = stmt.order_by(Order.id.desc()).limit(min(max(limit, 1), 200)).offset(max(offset, 0))
    return list((await db.execute(stmt)).scalars().all())


async def cancel_order(db: AsyncSession, user: User, order: Order) -> Order:
    if order.user_id != user.id and not user.is_staff:
        raise OrderError("Нет доступа к заявке", 403)
    if order.status != Order.STATUS_NEW:
        raise OrderError("Отменить можно только новую заявку. Напишите печатнику.", 409)
    order.status = Order.STATUS_CANCELLED
    await _release_spool(db, order)
    db.add(
        OrderEvent(
            order_id=order.id,
            status=Order.STATUS_CANCELLED,
            note="Отменена пользователем",
            created_by=user.id,
        )
    )
    await db.commit()
    return await get_order(db, order.id, user)


async def update_order_admin(
    db: AsyncSession,
    actor: User,
    order: Order,
    *,
    status: str | None = None,
    admin_note: str | None = None,
    printer_id: int | None | object = _UNSET,
    price_rub: int | None = None,
) -> Order:
    if not actor.is_admin:
        raise OrderError("Недостаточно прав", 403)

    if price_rub is not None:
        order.price_rub = max(0, int(price_rub))

    if printer_id is not _UNSET:
        if printer_id is None:
            order.printer_id = None
        else:
            printer = await db.get(Printer, int(printer_id))
            if printer is None:
                raise OrderError("Принтер не найден", 404)
            order.printer_id = printer.id

    if admin_note is not None:
        order.admin_note = admin_note.strip()[:2000]

    if status is not None:
        if status not in Order.STATUSES:
            raise OrderError("Неизвестный статус", 422)
        if status != order.status:
            await _transition(db, actor, order, status)
            db.add(
                OrderEvent(
                    order_id=order.id,
                    status=status,
                    note=admin_note.strip() if admin_note else "",
                    created_by=actor.id,
                )
            )
        elif admin_note:
            db.add(
                OrderEvent(
                    order_id=order.id,
                    status=order.status,
                    note=admin_note.strip(),
                    created_by=actor.id,
                )
            )

    await db.commit()
    return await get_order(db, order.id, actor)


async def _release_spool(db: AsyncSession, order: Order) -> None:
    if not order.spool_id or not order.weight_g:
        return
    spool = await db.get(Spool, order.spool_id)
    if spool is not None:
        await spools_service.release_for_order(db, spool, float(order.weight_g))


async def _transition(db: AsyncSession, actor: User, order: Order, status: str) -> None:
    """Сменить статус. Деньги платформа не проводит: оплата идёт напрямую печатнику."""
    if status in (Order.STATUS_CANCELLED, Order.STATUS_REJECTED):
        await _release_spool(db, order)

    order.status = status


# ---------- мастерская печатника ----------


async def workshop_orders(
    db: AsyncSession,
    *,
    status: str | None = None,
    query: str = "",
    limit: int = 200,
) -> list[Order]:
    stmt = select(Order).options(*_order_options()).order_by(Order.id.desc()).limit(min(limit, 300))
    if status == "queue":
        stmt = stmt.where(Order.status.in_((Order.STATUS_NEW, Order.STATUS_ACCEPTED, Order.STATUS_PRINTING)))
    elif status and status != "all":
        if status not in Order.STATUSES:
            raise OrderError("Неизвестный статус", 422)
        stmt = stmt.where(Order.status == status)
    rows = list((await db.execute(stmt)).scalars().all())
    text = query.strip().lower()
    if not text:
        return rows
    return [
        order
        for order in rows
        if text in order.number.lower()
        or text in order.title.lower()
        or text in order.user.display_name.lower()
        or text in order.material.lower()
    ]


def _ensure_workshop(actor: User) -> None:
    if not (actor.is_admin or actor.is_printer):
        raise OrderError("Доступно только печатникам и администраторам", 403)


def _order_file_materials(order: Order) -> set[str]:
    return {file.material for file in order.files if file.material}


async def _ensure_printer_fits(db: AsyncSession, order: Order, printer: Printer) -> None:
    materials = _order_file_materials(order)
    for material in sorted(materials):
        if material not in (printer.materials or []):
            raise OrderError(
                f"«{printer.name}» не заявлен для {pricing.material_label(material)}",
                409,
            )
    for file in order.files:
        if file.bbox and not _fits(file.bbox, printer):
            raise OrderError(
                f"«{file.orig_filename}» ({_dims(file.bbox)} мм) не помещается в «{printer.name}» "
                f"({printer.build_x}×{printer.build_y}×{printer.build_z} мм)",
                409,
            )


async def accept_order(
    db: AsyncSession, actor: User, order: Order, printer_id: int | None, comment: str = ""
) -> Order:
    _ensure_workshop(actor)
    if order.status != Order.STATUS_NEW:
        raise OrderError("Принять можно только новую заявку", 409)
    if printer_id is None:
        raise OrderError("Выберите принтер", 422)
    printer = await db.get(Printer, printer_id)
    if printer is None or not printer.is_active:
        raise OrderError("Принтер не найден или отключён", 404)
    await _ensure_printer_fits(db, order, printer)

    order.printer_id = printer.id
    await _transition(db, actor, order, Order.STATUS_ACCEPTED)
    order.decline_reason = ""
    note = comment.strip()[:2000] or f"Принят печатником на «{printer.name}»"
    if comment.strip():
        order.admin_note = comment.strip()[:2000]
    db.add(OrderEvent(order_id=order.id, status=Order.STATUS_ACCEPTED, note=note, created_by=actor.id))
    await db.commit()
    return await get_order(db, order.id, actor)


async def start_order(db: AsyncSession, actor: User, order: Order) -> Order:
    _ensure_workshop(actor)
    if order.status != Order.STATUS_ACCEPTED:
        raise OrderError("Начать печать можно только для принятой заявки", 409)
    await _transition(db, actor, order, Order.STATUS_PRINTING)
    db.add(
        OrderEvent(
            order_id=order.id,
            status=Order.STATUS_PRINTING,
            note="Печать начата",
            created_by=actor.id,
        )
    )
    await db.commit()
    return await get_order(db, order.id, actor)


async def finish_order(db: AsyncSession, actor: User, order: Order, comment: str = "") -> Order:
    _ensure_workshop(actor)
    if order.status != Order.STATUS_PRINTING:
        raise OrderError("Завершить можно только печатающуюся заявку", 409)
    await _transition(db, actor, order, Order.STATUS_DONE)
    db.add(
        OrderEvent(
            order_id=order.id,
            status=Order.STATUS_DONE,
            note=comment.strip()[:2000] or "Печать завершена",
            created_by=actor.id,
        )
    )
    await db.commit()
    return await get_order(db, order.id, actor)


async def decline_order(
    db: AsyncSession, actor: User, order: Order, reason: str, comment: str = ""
) -> Order:
    _ensure_workshop(actor)
    if order.status not in (Order.STATUS_NEW, Order.STATUS_ACCEPTED):
        raise OrderError("Отказаться можно только от новой или принятой заявки", 409)
    if reason not in DECLINE_REASONS:
        raise OrderError("Выберите причину отказа", 422)
    await _transition(db, actor, order, Order.STATUS_REJECTED)
    order.decline_reason = reason
    note = f"Отказ печатника: {DECLINE_REASONS[reason]}"
    if comment.strip():
        note += f". {comment.strip()[:1500]}"
        order.admin_note = comment.strip()[:2000]
    db.add(OrderEvent(order_id=order.id, status=Order.STATUS_REJECTED, note=note, created_by=actor.id))
    await db.commit()
    return await get_order(db, order.id, actor)


async def add_comment(db: AsyncSession, actor: User, order: Order, text: str) -> Order:
    _ensure_workshop(actor)
    note = text.strip()[:2000]
    if not note:
        raise OrderError("Комментарий пустой", 422)
    order.admin_note = note
    db.add(OrderEvent(order_id=order.id, status=order.status, note=note, created_by=actor.id))
    await db.commit()
    return await get_order(db, order.id, actor)


async def admin_stats(db: AsyncSession) -> dict:
    counts = dict((await db.execute(select(Order.status, func.count()).group_by(Order.status))).all())
    users_count = (await db.execute(select(func.count()).select_from(User))).scalar_one()
    now = datetime.now(timezone.utc)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    done_grams = (
        await db.execute(
            select(func.coalesce(func.sum(Order.weight_g), 0.0)).where(
                Order.status == Order.STATUS_DONE,
                Order.created_at >= month_start,
            )
        )
    ).scalar_one()

    return {
        "total": sum(counts.values()),
        "new": int(counts.get(Order.STATUS_NEW, 0)),
        "in_progress": int(counts.get(Order.STATUS_ACCEPTED, 0)) + int(counts.get(Order.STATUS_PRINTING, 0)),
        "done": int(counts.get(Order.STATUS_DONE, 0)),
        "rejected": int(counts.get(Order.STATUS_REJECTED, 0)),
        "users": int(users_count),
        "done_grams_month": round(float(done_grams), 1),
    }


async def recent_orders(db: AsyncSession, limit: int = 6) -> list[Order]:
    stmt = select(Order).options(*_order_options()).order_by(Order.id.desc()).limit(limit)
    return list((await db.execute(stmt)).scalars().all())
