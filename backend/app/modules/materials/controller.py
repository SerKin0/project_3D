"""HTTP-контроллер каталога, склада и библиотек печатников."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.connection import get_db
from app.deps import require_admin, require_workshop
from app.modules.materials import service
from app.modules.materials.models import (
    MaterialOut,
    MaterialsCatalogOut,
    MaterialUpdateIn,
    PrinterLibraryOut,
    PrinterMaterialIn,
    PrinterMaterialOut,
    StockAdjustIn,
)
from app.modules.users.orm import User

router = APIRouter(tags=["materials"])


@router.get("/materials", response_model=MaterialsCatalogOut)
async def materials_catalog(db: AsyncSession = Depends(get_db)) -> MaterialsCatalogOut:
    materials = await service.list_materials(db)
    palettes = await service.shared_palettes(db)
    payload = service.catalog_payload(materials, palettes)
    return MaterialsCatalogOut(**payload)


@router.get("/workshop/materials", response_model=PrinterLibraryOut)
async def my_materials(
    actor: User = Depends(require_workshop),
    db: AsyncSession = Depends(get_db),
) -> PrinterLibraryOut:
    items = await service.list_printer_materials(db, actor.id)
    return PrinterLibraryOut(items=[PrinterMaterialOut(**item) for item in items])


@router.post(
    "/workshop/materials",
    response_model=PrinterMaterialOut,
    status_code=status.HTTP_201_CREATED,
)
async def add_my_material(
    payload: PrinterMaterialIn,
    actor: User = Depends(require_workshop),
    db: AsyncSession = Depends(get_db),
) -> PrinterMaterialOut:
    try:
        item = await service.add_printer_material(
            db, actor.id, payload.material, payload.color_code
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return PrinterMaterialOut(**item)


@router.delete(
    "/workshop/materials/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def remove_my_material(
    item_id: int,
    actor: User = Depends(require_workshop),
    db: AsyncSession = Depends(get_db),
) -> None:
    removed = await service.remove_printer_material(db, actor.id, item_id)
    if not removed:
        raise HTTPException(status_code=404, detail="Цвет не найден в вашей библиотеке")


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
