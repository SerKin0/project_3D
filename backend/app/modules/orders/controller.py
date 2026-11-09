"""HTTP-контроллер заявок."""

from fastapi import APIRouter, Query
from fastapi import HTTPException

from app.deps import CurrentUser, DbSession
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
    scope: str = Query("mine", pattern="^(mine|all)$"),
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[OrderOut]:
    try:
        orders = await service.list_orders(db, user, status=status, scope=scope, limit=limit, offset=offset)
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
def rpc_materials_catalog() -> dict:
    return pricing.catalog()


@registry.register("orders.statuses")
def rpc_order_statuses() -> list[dict[str, str]]:
    return [{"code": code, "label": label} for code, label in STATUS_LABELS.items()]
