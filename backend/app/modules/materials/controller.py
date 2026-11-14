"""HTTP-контроллер каталога и склада материалов."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.connection import get_db
from app.deps import require_admin
from app.modules.materials import service
from app.modules.materials.models import (
    MaterialOut,
    MaterialsCatalogOut,
    MaterialUpdateIn,
    StockAdjustIn,
)
from app.modules.users.orm import User

router = APIRouter(tags=["materials"])


@router.get("/materials", response_model=MaterialsCatalogOut)
async def materials_catalog(db: AsyncSession = Depends(get_db)) -> MaterialsCatalogOut:
    materials = await service.list_materials(db)
    payload = service.catalog_payload(materials)
    return MaterialsCatalogOut(**payload)


@router.patch("/admin/materials/{code}", response_model=MaterialOut)
async def update_material(
    code: str,
    payload: MaterialUpdateIn,
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> MaterialOut:
    try:
        material = await service.update_material(db, code, payload)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return MaterialOut(**material)


@router.post("/admin/materials/{code}/stock", response_model=MaterialOut)
async def adjust_stock(
    code: str,
    payload: StockAdjustIn,
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> MaterialOut:
    material = await service.adjust_stock(db, code, payload.delta_g)
    if material is None:
        raise HTTPException(status_code=404, detail="Неизвестный материал")
    return MaterialOut(**material)
