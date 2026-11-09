"""Бизнес-логика заявок: расчёт, создание, статусы, оплата."""

from datetime import date
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.files.orm import StoredFile
from app.modules.orders.models import OrderCreateIn, OrderDraftIn
from app.modules.orders.orm import Order, OrderEvent
from app.modules.printers.orm import Printer
from app.modules.users import service as users_service
from app.modules.users.orm import CreditTransaction, User
from app.services import pricing


class OrderError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


_UNSET = object()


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


def _fit_warnings(
    printers: list[Printer],
    files: list[StoredFile],
    material: str,
    printer_id: int | None,
) -> list[str]:
    warnings: list[str] = []
    selected: Printer | None = None

    if printer_id is not None:
        selected = next((printer for printer in printers if printer.id == printer_id), None)
        if selected is None:
            raise OrderError("Принтер не найден или отключён", 404)
        if material not in (selected.materials or []):
            warnings.append(f"Принтер «{selected.name}» не заявлен для {material}.")
        for file in files:
            if file.bbox and not _fits(file.bbox, selected):
                warnings.append(
                    f"«{file.orig_filename}» ({_dims(file.bbox)} мм) не помещается в «{selected.name}»."
                )
    else:
        capable = [printer for printer in printers if material in (printer.materials or [])]
        if not printers:
            warnings.append("Парк принтеров не настроен — оператор подберёт оборудование.")
        elif not capable:
            warnings.append(f"Сейчас нет активного принтера с материалом {material}.")
        for file in files:
            if file.bbox and capable and not any(_fits(file.bbox, printer) for printer in capable):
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


def _dims(bbox: list[float]) -> str:
    return "×".join(f"{float(value):.1f}".rstrip("0").rstrip(".") for value in bbox)


def _decide_billing(
    user: User,
    material: str,
    weight_g: float | None,
    price_credits: int,
    quota: dict | None,
    balance: int,
) -> str:
    if weight_g is None:
        return "manual"
    if (
        user.is_staff
        and material in pricing.QUOTA_MATERIALS
        and quota is not None
        and weight_g <= float(quota["remaining"]) + 0.05
    ):
        return "quota"
    if price_credits > 0 and balance >= price_credits:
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

    try:
        base = pricing.compute_quote(
            [file.volume_mm3 for file in files],
            payload.material,
            payload.quality,
            payload.infill_pct,
            payload.quantity,
            payload.postprocessing,
        )
    except ValueError as error:
        raise OrderError(str(error), 422) from error

    balance = await users_service.balance_credits(db, user.id)
    quota = await users_service.quota_info(db, user)
    printers = await _active_printers(db)

    warnings = list(base["warnings"])
    warnings.extend(_fit_warnings(printers, files, payload.material, payload.printer_id))

    billing = _decide_billing(
        user, payload.material, base["weight_g"], base["price_credits"], quota, balance
    )

    if billing == "manual" and base["weight_g"] is not None:
        if (
            user.is_staff
            and payload.material in pricing.QUOTA_MATERIALS
            and quota is not None
            and float(quota["remaining"]) < float(base["weight_g"])
        ):
            warnings.append(
                f"Бесплатного остатка не хватает: {quota['remaining']} г, а нужно {base['weight_g']} г."
            )
        if balance < base["price_credits"]:
            warnings.append(
                f"Кредитов недостаточно ({balance} из {base['price_credits']}) — заявку подтвердит оператор."
            )

    amount_due = 0 if billing == "quota" else int(base["price_credits"])
    return {
        "weight_g": base["weight_g"],
        "price_credits": int(base["price_credits"]),
        "print_minutes": base["print_minutes"],
        "billing": billing,
        "amount_due_credits": amount_due,
        "balance_credits": balance,
        "quota": quota,
        "warnings": warnings,
        "breakdown": base["breakdown"],
        "files_count": len(files),
        "infill_pct": base["infill_pct"],
        "quantity": base["quantity"],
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

    title = payload.title.strip()
    if not title:
        stem = Path(files[0].orig_filename).stem
        title = stem if len(files) == 1 else f"{stem} и ещё {len(files) - 1}"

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
        print_minutes=quote["print_minutes"],
        deadline=payload.deadline,
    )
    db.add(order)
    await db.flush()

    for file in files:
        file.order_id = order.id

    db.add(
        OrderEvent(
            order_id=order.id,
            status=Order.STATUS_NEW,
            note="Заявка создана",
            created_by=user.id,
        )
    )
    await db.commit()
    return await get_order(db, order.id, user)


async def get_order(db: AsyncSession, order_id: int, user: User) -> Order:
    stmt = (
        select(Order)
        .where(Order.id == order_id)
        .options(
            selectinload(Order.files),
            selectinload(Order.events).selectinload(OrderEvent.author),
            selectinload(Order.user),
            selectinload(Order.printer),
        )
        .execution_options(populate_existing=True)
    )
    order = (await db.execute(stmt)).scalar_one_or_none()
    if order is None or (order.user_id != user.id and not user.is_admin):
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
    stmt = select(Order)
    if scope != "all" or not user.is_admin:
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
        raise OrderError("Отменить можно только новую заявку. Напишите оператору.", 409)
    order.status = Order.STATUS_CANCELLED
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


async def _charge_and_transition(db: AsyncSession, actor: User, order: Order, status: str) -> None:
    if status == Order.STATUS_ACCEPTED and order.billing == "credits" and not order.charged:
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

    if status in (Order.STATUS_CANCELLED, Order.STATUS_REJECTED) and order.charged:
        await users_service.add_credits(
            db,
            order.user_id,
            int(order.price_credits),
            f"Возврат по заявке {order.number}",
            order_id=order.id,
            created_by=actor.id,
        )
        order.charged = False

    order.status = status


async def admin_stats(db: AsyncSession) -> dict:
    counts = dict((await db.execute(select(Order.status, func.count()).group_by(Order.status))).all())
    users_count = (await db.execute(select(func.count()).select_from(User))).scalar_one()
    month_start, _ = users_service.month_bounds()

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
    stmt = select(Order).order_by(Order.id.desc()).limit(limit)
    return list((await db.execute(stmt)).scalars().all())
