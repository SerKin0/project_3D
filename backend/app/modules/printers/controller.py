"""HTTP-контроллер принтеров (публичный список + админ-CRUD)."""

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.connection import get_db
from app.deps import CurrentUser, require_admin
from app.modules.printers import service
from app.modules.printers.models import PrinterCreateIn, PrinterOut, PrinterUpdateIn
from app.modules.users.orm import User

router = APIRouter(tags=["printers"])


@router.get("/printers", response_model=list[PrinterOut])
async def list_printers(
    user: CurrentUser,
    admin: bool = False,
    db: AsyncSession = Depends(get_db),
) -> list[PrinterOut]:
    include_inactive = bool(admin and user.is_admin)
    printers = await service.list_printers(db, include_inactive=include_inactive)
    return [PrinterOut.model_validate(printer) for printer in printers]


@router.get("/printers/mine", response_model=list[PrinterOut])
async def list_my_printers(
    user: CurrentUser,
    db: AsyncSession = Depends(get_db),
) -> list[PrinterOut]:
    printers = await service.list_owner_printers(db, user.id)
    return [PrinterOut.model_validate(printer) for printer in printers]


@router.post("/printers/mine", response_model=PrinterOut, status_code=201)
async def create_my_printer(
    payload: PrinterCreateIn,
    user: CurrentUser,
    db: AsyncSession = Depends(get_db),
) -> PrinterOut:
    data = payload.model_dump()
    data["owner_id"] = user.id
    data["owner_name"] = user.display_name
    try:
        printer = await service.create_printer(db, PrinterCreateIn(**data))
    except service.PrinterError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    return PrinterOut.model_validate(printer)


@router.patch("/printers/mine/{printer_id}", response_model=PrinterOut)
async def update_my_printer(
    printer_id: int,
    payload: PrinterUpdateIn,
    user: CurrentUser,
    db: AsyncSession = Depends(get_db),
) -> PrinterOut:
    printer = await service.get_printer(db, printer_id)
    if printer is None or printer.owner_id != user.id:
        raise HTTPException(status_code=404, detail="Принтер не найден")
    values = payload.model_dump(exclude_unset=True)
    values.pop("owner_id", None)
    values.pop("owner_name", None)
    try:
        updated = await service.update_printer(db, printer, PrinterUpdateIn(**values))
    except service.PrinterError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    return PrinterOut.model_validate(updated)


@router.delete("/printers/mine/{printer_id}", status_code=204)
async def delete_my_printer(
    printer_id: int,
    user: CurrentUser,
    db: AsyncSession = Depends(get_db),
) -> Response:
    printer = await service.get_printer(db, printer_id)
    if printer is None or printer.owner_id != user.id:
        raise HTTPException(status_code=404, detail="Принтер не найден")
    await service.delete_printer(db, printer)
    return Response(status_code=204)


@router.post("/admin/printers", response_model=PrinterOut, status_code=201)
async def create_printer(
    payload: PrinterCreateIn,
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> PrinterOut:
    try:
        printer = await service.create_printer(db, payload)
    except service.PrinterError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    return PrinterOut.model_validate(printer)


@router.patch("/admin/printers/{printer_id}", response_model=PrinterOut)
async def update_printer(
    printer_id: int,
    payload: PrinterUpdateIn,
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> PrinterOut:
    printer = await service.get_printer(db, printer_id)
    if printer is None:
        raise HTTPException(status_code=404, detail="Принтер не найден")
    try:
        updated = await service.update_printer(db, printer, payload)
    except service.PrinterError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    return PrinterOut.model_validate(updated)


@router.delete("/admin/printers/{printer_id}", status_code=204)
async def delete_printer(
    printer_id: int,
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> Response:
    printer = await service.get_printer(db, printer_id)
    if printer is None:
        raise HTTPException(status_code=404, detail="Принтер не найден")
    await service.delete_printer(db, printer)
    return Response(status_code=204)
