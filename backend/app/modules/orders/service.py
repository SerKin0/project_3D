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
from app.modules.users import service as users_service
from app.modules.users.orm import CreditTransaction, User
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
    "material_missing": "Нет нужного материала в наличии",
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


def printer_fits(
    printers: list[Printer], files: list[StoredFile], material: str
) -> list[dict]:
    """Для каждой карточки принтера: подходит ли материал и габариты."""
    result = []
    for printer in printers:
        reasons: list[str] = []
        material_ok = material in (printer.materials or [])
        if not material_ok:
            reasons.append(f"Нет материала {pricing.material_label(material)}")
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
    material: str,
    printer_id: int | None,
) -> list[str]:
    warnings: list[str] = []
    fits = {item["id"]: item for item in printer_fits(printers, files, material)}

    if printer_id is not None:
        selected = next((printer for printer in printers if printer.id == printer_id), None)
        if selected is None:
            raise OrderError("Принтер не найден или отключён", 404)
        info = fits.get(selected.id)
        if info:
            for reason in info["reasons"]:
                warnings.append(f"«{selected.name}»: {reason}.")
    else:
        capable = [printer for printer in printers if material in (printer.materials or [])]
        if not printers:
            warnings.append("Парк принтеров не настроен — оператор подберёт оборудование.")
        elif not capable:
            warnings.append(f"Сейчас нет активного принтера с материалом {material}.")
        else:
            for file in files:
                if file.bbox and not any(_fits(file.bbox, printer) for printer in capable):
                    warnings.append(
                        f"«{file.orig_filename}» ({_dims(file.bbox)} мм) не помещается ни в один принтер "
                        "с этим материалом — потребуется масштаб или разбиение."
                    )

    for file in files:
        if file.bbox and max(file.bbox) > 1000:
            warnings.append(
                f"«{file.orig_filename}»: габариты {_dims(file.bbox)} мм выглядят подозрительно — "
                "возможно, модель в дюймах или метрах."
            )
        if file.watertight is False:
            warnings.append(f"«{file.orig_filename}»: меш не замкнут, объём и вес могут быть неточными.")
        if file.parse_error:
            warnings.append(f"«{file.orig_filename}»: {file.parse_error}.")
    return list(dict.fromkeys(warnings))


def _decide_billing(
    weight_g: float | None,
    price_credits: int,
    balance: int,
    *,
    own_material: bool,
    spool_ok: bool,
) -> str:
    if weight_g is None:
        return "manual"
    if own_material:
        if spool_ok and balance >= price_credits:
            return "spool"
        return "manual"
    if price_credits <= 0:
        return "credits"
    if balance >= price_credits:
        return "credits"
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

    prices = await materials_service.price_map(db)
    own_material = payload.spool_id is not None

    quantities_by_id: dict[int, int] = {}
    if payload.quantities:
        for file_id, value in zip(payload.file_ids, payload.quantities):
            quantities_by_id.setdefault(int(file_id), max(1, min(50, int(value))))
    resolved_quantities = (
        [quantities_by_id.get(file.id, payload.quantity) for file in files]
        if payload.quantities
        else None
    )

    try:
        base = pricing.compute_quote(
            [file.volume_mm3 for file in files],
            payload.material,
            payload.quality,
            payload.infill_pct,
            payload.quantity,
            payload.postprocessing,
            price_per_kg_rub=prices.get(payload.material),
            own_material=own_material,
            quantities=resolved_quantities,
        )
    except ValueError as error:
        raise OrderError(str(error), 422) from error

    # Своя катушка закрывает потребность в цвете: проверяем только склад
    # мастерской, а не палитру печатников.
    if not own_material and not await materials_service.color_available(
        db, payload.material, payload.color
    ):
        label = pricing.material_label(payload.material)
        color = pricing.color_label(payload.color)
        raise OrderError(
            f"Цвет «{color}» для {label} не заявлен в палитре мастерской. "
            "Выберите цвет из доступных — так заказ не придётся отменять.",
            422,
        )

    balance = await users_service.balance_credits(db, user.id)
    printers = await _active_printers(db)
    fits = printer_fits(printers, files, payload.material)

    warnings = list(base["warnings"])
    warnings.extend(_fit_warnings(printers, files, payload.material, payload.printer_id))

    spool: Spool | None = None
    if payload.spool_id is not None:
        if base["weight_g"] is None:
            warnings.append("Вес пока неизвестен — катушку нельзя зарезервировать до анализа модели.")
        else:
            try:
                spool = await spools_service.get_for_order(
                    db, user, payload.spool_id, payload.material, float(base["weight_g"])
                )
            except spools_service.SpoolError as error:
                raise OrderError(error.message, error.status_code) from error

    billing = _decide_billing(
        base["weight_g"],
        int(base["price_credits"]),
        balance,
        own_material=own_material,
        spool_ok=spool is not None,
    )

    material = await materials_service.get_material(db, payload.material)
    if material and material["stock_g"] <= 0 and not own_material:
        warnings.append(
            f"{pricing.material_label(payload.material)} сейчас нет на складе — оператор подтвердит наличие или срок."
        )

    if billing == "manual" and base["weight_g"] is not None:
        if own_material and spool is None:
            warnings.append("Катушка не выбрана или не принята — материал будет оплачен как обычно.")
        if balance < int(base["price_credits"]):
            warnings.append(
                f"Кредитов недостаточно ({balance} из {base['price_credits']}) — заявку подтвердит оператор."
            )

    amount_due = int(base["price_credits"]) if billing in ("credits", "spool") else 0
    return {
        "weight_g": base["weight_g"],
        "price_credits": int(base["price_credits"]),
        "price_rub": int(base["price_rub"]),
        "material_rub": base["material_rub"],
        "machine_rub": base["machine_rub"],
        "postprocessing_rub": base["postprocessing_rub"],
        "credit_rub_rate": base["credit_rub_rate"],
        "print_minutes": base["print_minutes"],
        "billing": billing,
        "amount_due_credits": amount_due,
        "amount_due_rub": pricing.credits_to_rub(amount_due),
        "balance_credits": balance,
        "balance_rub": pricing.credits_to_rub(balance),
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
    }


async def create_order(db: AsyncSession, user: User, payload: OrderCreateIn) -> Order:
    if payload.deadline and payload.deadline < date.today():
        raise OrderError("Дедлайн уже прошёл — выберите другую дату", 422)
    if payload.color not in {color["code"] for color in pricing.COLORS}:
        raise OrderError("Неизвестный цвет", 422)

    files = await load_files(db, user, payload.file_ids, require=True)
    quote = await build_quote(db, user, payload, files=files)
    if payload.spool_id is not None and quote["weight_g"] is None:
        raise OrderError(
            "Не удалось определить вес модели — катушку нельзя применить. "
            "Загрузите другой файл или выберите оплату кредитами.",
            422,
        )

    title = payload.title.strip()
    if not title:
        stem = Path(files[0].orig_filename).stem
        title = stem if len(files) == 1 else f"{stem} и ещё {len(files) - 1}"

    spool: Spool | None = None
    if payload.spool_id is not None and quote["weight_g"] is not None:
        try:
            spool = await spools_service.get_for_order(
                db, user, payload.spool_id, payload.material, float(quote["weight_g"])
            )
        except spools_service.SpoolError as error:
            raise OrderError(error.message, error.status_code) from error
        await spools_service.reserve_for_order(db, spool, float(quote["weight_g"]))

    order = Order(
        user_id=user.id,
        printer_id=payload.printer_id,
        title=title[:255],
        comment=payload.comment.strip()[:4000],
        material=payload.material,
        color=payload.color,
        quality=payload.quality,
        infill_pct=quote["infill_pct"],
        quantity=quote["quantity"],
        postprocessing=quote["postprocessing"],
        status=Order.STATUS_NEW,
        billing=quote["billing"],
        weight_g=quote["weight_g"],
        price_credits=quote["price_credits"],
        price_rub=quote["price_rub"],
        print_minutes=quote["print_minutes"],
        deadline=payload.deadline,
        spool_id=spool.id if spool else None,
    )
    db.add(order)
    await db.flush()

    per_file_quantities = quote.get("quantities") or [quote["quantity"]] * len(files)
    for file, file_quantity in zip(files, per_file_quantities):
        file.order_id = order.id
        file.quantity = max(1, int(file_quantity))

    note = "Заявка создана"
    if spool is not None:
        note += f" · материал заказчика: катушка #{spool.id}, {quote['weight_g']} г"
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
    price_credits: int | None = None,
) -> Order:
    if not actor.is_admin:
        raise OrderError("Недостаточно прав", 403)

    if price_credits is not None:
        if order.charged:
            raise OrderError("Заявка уже оплачена — сначала отмените оплату статусом", 409)
        order.price_credits = max(0, int(price_credits))
        order.price_rub = int(round(order.price_credits * pricing.credit_rub_rate()))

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
            await _charge_and_transition(db, actor, order, status)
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


async def _charge_and_transition(db: AsyncSession, actor: User, order: Order, status: str) -> None:
    if status == Order.STATUS_ACCEPTED and order.billing in ("credits", "spool") and not order.charged:
        price = int(order.price_credits)
        if price > 0:
            balance = await users_service.balance_credits(db, order.user_id)
            if balance < price:
                raise OrderError(
                    f"Недостаточно кредитов у пользователя: {balance} из {price}. Начислите кредиты или смените оплату.",
                    409,
                )
            await users_service.add_credits(
                db,
                order.user_id,
                -price,
                f"Оплата заявки {order.number}",
                order_id=order.id,
                created_by=actor.id,
            )
            order.charged = True

    if status in (Order.STATUS_CANCELLED, Order.STATUS_REJECTED):
        if order.charged:
            await users_service.add_credits(
                db,
                order.user_id,
                int(order.price_credits),
                f"Возврат по заявке {order.number}",
                order_id=order.id,
                created_by=actor.id,
            )
            order.charged = False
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


async def _ensure_printer_fits(db: AsyncSession, order: Order, printer: Printer) -> None:
    if order.material not in (printer.materials or []):
        raise OrderError(
            f"«{printer.name}» не заявлен для {pricing.material_label(order.material)}",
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
    await _charge_and_transition(db, actor, order, Order.STATUS_ACCEPTED)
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
    await _charge_and_transition(db, actor, order, Order.STATUS_PRINTING)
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
    await _charge_and_transition(db, actor, order, Order.STATUS_DONE)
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
    await _charge_and_transition(db, actor, order, Order.STATUS_REJECTED)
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
    credits_total = (
        await db.execute(select(func.coalesce(func.sum(CreditTransaction.delta), 0)))
    ).scalar_one()

    return {
        "total": sum(counts.values()),
        "new": int(counts.get(Order.STATUS_NEW, 0)),
        "in_progress": int(counts.get(Order.STATUS_ACCEPTED, 0)) + int(counts.get(Order.STATUS_PRINTING, 0)),
        "done": int(counts.get(Order.STATUS_DONE, 0)),
        "rejected": int(counts.get(Order.STATUS_REJECTED, 0)),
        "users": int(users_count),
        "done_grams_month": round(float(done_grams), 1),
        "credits_balance_total": int(credits_total),
    }


async def recent_orders(db: AsyncSession, limit: int = 6) -> list[Order]:
    stmt = select(Order).options(*_order_options()).order_by(Order.id.desc()).limit(limit)
    return list((await db.execute(stmt)).scalars().all())
