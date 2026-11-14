"""HTTP-контроллер катушек заказчиков и их приёма мастерской."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.connection import get_db
from app.deps import get_current_user, require_workshop
from app.modules.spools import service
from app.modules.spools.models import SpoolCreateIn, SpoolDeclineIn, SpoolOut
from app.modules.users.orm import User

router = APIRouter(prefix="/spools", tags=["spools"])
workshop_router = APIRouter(prefix="/workshop/spools", tags=["workshop"])


def _out(spool) -> SpoolOut:
    return SpoolOut(**service.spool_payload(spool))


@router.get("", response_model=list[SpoolOut])
async def my_spools(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> list[SpoolOut]:
    rows = await service.list_mine(db, user.id)
    return [_out(row) for row in rows]


@router.post("", response_model=SpoolOut, status_code=201)
async def create_spool(
    payload: SpoolCreateIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SpoolOut:
    try:
        spool = await service.create_spool(db, user, payload)
    except service.SpoolError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    return _out(spool)


@router.delete("/{spool_id}", response_model=SpoolOut)
async def cancel_spool(
    spool_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SpoolOut:
    spool = await service.get_spool(db, spool_id)
    if spool is None:
        raise HTTPException(status_code=404, detail="Катушка не найдена")
    try:
        spool = await service.cancel_offered(db, user, spool)
    except service.SpoolError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    return _out(spool)


@workshop_router.get("", response_model=list[SpoolOut])
async def workshop_spools(
    _: User = Depends(require_workshop),
    db: AsyncSession = Depends(get_db),
    status: str | None = None,
) -> list[SpoolOut]:
    try:
        rows = await service.list_all(db, status=status)
    except service.SpoolError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    return [_out(row) for row in rows]


@workshop_router.post("/{spool_id}/accept", response_model=SpoolOut)
async def accept_spool(
    spool_id: int,
    actor: User = Depends(require_workshop),
    db: AsyncSession = Depends(get_db),
) -> SpoolOut:
    spool = await service.get_spool(db, spool_id)
    if spool is None:
        raise HTTPException(status_code=404, detail="Катушка не найдена")
    try:
        spool = await service.accept(db, actor, spool)
    except service.SpoolError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    return _out(spool)


@workshop_router.post("/{spool_id}/decline", response_model=SpoolOut)
async def decline_spool(
    spool_id: int,
    payload: SpoolDeclineIn,
    actor: User = Depends(require_workshop),
    db: AsyncSession = Depends(get_db),
) -> SpoolOut:
    spool = await service.get_spool(db, spool_id)
    if spool is None:
        raise HTTPException(status_code=404, detail="Катушка не найдена")
    try:
        spool = await service.decline(db, actor, spool, payload.reason)
    except service.SpoolError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    return _out(spool)
