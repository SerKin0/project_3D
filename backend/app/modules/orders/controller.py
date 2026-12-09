"""HTTP-контроллер заявок."""

import io
import zipfile
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

from app.deps import CurrentUser, DbSession
from app.modules.materials import service as materials_service
from app.modules.orders import service
from app.modules.orders.models import (
    OrderCreateIn,
    OrderDetailOut,
    OrderOut,
    QuoteIn,
    QuoteOut,
)
from app.rpc import registry
from app.services import pricing
from app.services.storage import storage

router = APIRouter(prefix="/orders", tags=["orders"])

STATUS_LABELS = {
    "new": "Новая",
    "accepted": "Принята",
    "printing": "Печатается",
    "done": "Готова",
    "rejected": "Отклонена",
    "cancelled": "Отменена",
}


@router.post("/quote", response_model=QuoteOut)
async def quote_order(payload: QuoteIn, user: CurrentUser, db: DbSession) -> QuoteOut:
    try:
        result = await service.build_quote(db, user, payload)
    except service.OrderError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    return QuoteOut(**result)


@router.post("", response_model=OrderDetailOut, status_code=201)
async def create_order(payload: OrderCreateIn, user: CurrentUser, db: DbSession) -> OrderDetailOut:
    try:
        order = await service.create_order(db, user, payload)
    except service.OrderError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    return OrderDetailOut.model_validate(order)


@router.get("", response_model=list[OrderOut])
async def list_orders(
    user: CurrentUser,
    db: DbSession,
    status: str | None = Query(None),
    scope: str = Query("mine", pattern="^(mine|all|queue)$"),
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[OrderOut]:
    try:
        orders = await service.list_orders(
            db, user, status=status, scope=scope, limit=limit, offset=offset
        )
    except service.OrderError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    return [OrderOut.model_validate(order) for order in orders]


@router.get("/{order_id}", response_model=OrderDetailOut)
async def get_order(order_id: int, user: CurrentUser, db: DbSession) -> OrderDetailOut:
    try:
        order = await service.get_order(db, order_id, user)
    except service.OrderError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    return OrderDetailOut.model_validate(order)


@router.get("/{order_id}/archive")
async def download_archive(order_id: int, user: CurrentUser, db: DbSession):
    """ZIP с моделями заказа: для печатника, владельца и администратора."""
    try:
        order = await service.get_order(db, order_id, user)
    except service.OrderError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    if not order.files:
        raise HTTPException(status_code=404, detail="В заявке нет файлов")

    buffer = io.BytesIO()
    used_names: set[str] = set()
    included = 0
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for item in order.files:
            path = storage.path(item.stored_key)
            if not path.exists():
                continue
            name = _unique_name(item.orig_filename, used_names)
            archive.write(path, arcname=name)
            included += 1
        archive.writestr("order.txt", _archive_readme(order).encode("utf-8"))

    if included == 0:
        raise HTTPException(status_code=410, detail="Файлы заказа потеряны в хранилище")

    buffer.seek(0)
    filename = f"{order.number}-models.zip"
    return StreamingResponse(
        buffer,
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )


def _unique_name(name: str, used: set[str]) -> str:
    candidate = name or "model.stl"
    if candidate not in used:
        used.add(candidate)
        return candidate
    stem, dot, ext = candidate.rpartition(".")
    if not dot:
        stem, ext = candidate, ""
    index = 2
    while True:
        variant = f"{stem}-{index}.{ext}" if ext else f"{stem}-{index}"
        if variant not in used:
            used.add(variant)
            return variant
        index += 1


def _archive_readme(order) -> str:
    dimensions = []
    for file in order.files:
        if file.bbox:
            dimensions.append(
                f"- {file.orig_filename}: "
                + " × ".join(f"{float(value):g}" for value in file.bbox)
                + " мм"
            )
        else:
            dimensions.append(f"- {file.orig_filename}: габариты не определены")

    color_lines = []
    for item in getattr(order, "color_map", None) or []:
        if not isinstance(item, dict):
            continue
        file = next((row for row in order.files if row.id == item.get("file_id")), None)
        if file is None:
            continue
        source_name = ""
        for color in file.colors or []:
            if isinstance(color, dict) and str(color.get("hex", "")).lower() == item.get("hex"):
                source_name = str(color.get("name") or "")
                break
        label = pricing.color_label(str(item.get("color", "")))
        suffix = f" ({source_name})" if source_name else ""
        color_lines.append(f"- {file.orig_filename}: {item.get('hex')} -> {label}{suffix}")

    return "\n".join(
        [
            f"Заявка {order.number}: {order.title}",
            f"Клиент: {order.user.display_name}",
            f"Материал: {pricing.material_label(order.material)}, цвет: {pricing.color_label(order.color)}",
            f"Качество: {pricing.quality_label(order.quality)}, заполнение: {order.infill_pct}%, "
            f"количество: {order.quantity}",
            f"Вес: {order.weight_g or 'н/д'} г, время печати: {order.print_minutes or 'н/д'} мин",
            f"Стоимость: {order.price_rub} ₽",
            f"Принтер: {order.printer.name if order.printer else 'не назначен'}",
            f"Дедлайн: {order.deadline or 'не указан'}",
            *(["", "Цвета модели:", *color_lines] if color_lines else []),
            "",
            "Файлы:",
            *dimensions,
            "",
            f"Комментарий заказчика: {order.comment or 'нет'}",
            "",
            "Сгенерировано сервисом «3D-печать ННГУ».",
        ]
    )


@router.post("/{order_id}/cancel", response_model=OrderDetailOut)
async def cancel_order(order_id: int, user: CurrentUser, db: DbSession) -> OrderDetailOut:
    try:
        order = await service.get_order(db, order_id, user)
        order = await service.cancel_order(db, user, order)
    except service.OrderError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    return OrderDetailOut.model_validate(order)


# ---------- RPC-методы (см. app/rpc) ----------


@registry.register("materials.catalog")
async def rpc_materials_catalog() -> dict:
    from app.db.connection import SessionLocal

    async with SessionLocal() as db:
        materials = await materials_service.list_materials(db)
        palettes = await materials_service.shared_palettes(db)
        return materials_service.catalog_payload(materials, palettes)


@registry.register("orders.statuses")
def rpc_order_statuses() -> list[dict[str, str]]:
    return [{"code": code, "label": label} for code, label in STATUS_LABELS.items()]
