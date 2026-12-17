"""Парк принтеров."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.printers.models import PrinterCreateIn, PrinterUpdateIn
from app.modules.printers.orm import Printer
from app.modules.users.orm import User
from app.services import pricing


class PrinterError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _sync_materials(printer: Printer) -> None:
    """Материалы принтера определяются его технологией и параметрами печати."""
    printer.materials = pricing.derive_printer_materials(
        printer.technology,
        printer.max_nozzle_temp_c,
        enclosed=bool(printer.enclosed),
        chamber_heater=bool(printer.chamber_heater),
    )


async def list_printers(db: AsyncSession, include_inactive: bool = False) -> list[Printer]:
    stmt = select(Printer).order_by(Printer.id)
    if not include_inactive:
        stmt = stmt.where(Printer.is_active.is_(True))
    return list((await db.execute(stmt)).scalars().all())


async def list_owner_printers(db: AsyncSession, owner_id: int) -> list[Printer]:
    stmt = (
        select(Printer)
        .where(Printer.owner_id == owner_id)
        .order_by(Printer.id)
    )
    return list((await db.execute(stmt)).scalars().all())


async def get_printer(db: AsyncSession, printer_id: int) -> Printer | None:
    return await db.get(Printer, printer_id)


async def _resolve_owner(db: AsyncSession, owner_id: int) -> User:
    owner = await db.get(User, owner_id)
    if owner is None:
        raise PrinterError("Пользователь не найден", 404)
    return owner


async def create_printer(db: AsyncSession, payload: PrinterCreateIn) -> Printer:
    printer = Printer(
        **payload.model_dump(exclude={"materials", "owner_id"}),
        materials=[],
        owner_id=None,
    )
    if payload.owner_id is not None:
        owner = await _resolve_owner(db, payload.owner_id)
        printer.owner_id = owner.id
        printer.owner_name = owner.display_name
    _sync_materials(printer)
    db.add(printer)
    await db.commit()
    await db.refresh(printer)
    return printer


async def update_printer(db: AsyncSession, printer: Printer, payload: PrinterUpdateIn) -> Printer:
    values = payload.model_dump(exclude_unset=True)
    values.pop("materials", None)
    if "owner_id" in values:
        owner_id = values.pop("owner_id")
        if owner_id is None:
            if printer.owner_id is not None:
                printer.owner_name = ""
            printer.owner_id = None
        else:
            owner = await _resolve_owner(db, int(owner_id))
            printer.owner_id = owner.id
            printer.owner_name = owner.display_name
    for field, value in values.items():
        if value is not None:
            setattr(printer, field, value)
    _sync_materials(printer)
    await db.commit()
    await db.refresh(printer)
    return printer


async def delete_printer(db: AsyncSession, printer: Printer) -> None:
    await db.delete(printer)
    await db.commit()
