"""Парк принтеров."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.printers.models import PrinterCreateIn, PrinterUpdateIn
from app.modules.printers.orm import Printer
from app.services import pricing


class PrinterError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _validate_materials(materials: list[str]) -> list[str]:
    unknown = [code for code in materials if code not in pricing.MATERIALS]
    if unknown:
        raise PrinterError(f"Неизвестные материалы: {', '.join(unknown)}")
    return list(dict.fromkeys(materials))


async def list_printers(db: AsyncSession, include_inactive: bool = False) -> list[Printer]:
    stmt = select(Printer).order_by(Printer.id)
    if not include_inactive:
        stmt = stmt.where(Printer.is_active.is_(True))
    return list((await db.execute(stmt)).scalars().all())


async def get_printer(db: AsyncSession, printer_id: int) -> Printer | None:
    return await db.get(Printer, printer_id)


async def create_printer(db: AsyncSession, payload: PrinterCreateIn) -> Printer:
    materials = _validate_materials(payload.materials)
    printer = Printer(**payload.model_dump(exclude={"materials"}), materials=materials)
    db.add(printer)
    await db.commit()
    await db.refresh(printer)
    return printer


async def update_printer(db: AsyncSession, printer: Printer, payload: PrinterUpdateIn) -> Printer:
    values = payload.model_dump(exclude_unset=True)
    if "materials" in values and values["materials"] is not None:
        values["materials"] = _validate_materials(values["materials"])
    for field, value in values.items():
        if value is not None:
            setattr(printer, field, value)
    await db.commit()
    await db.refresh(printer)
    return printer


async def delete_printer(db: AsyncSession, printer: Printer) -> None:
    await db.delete(printer)
    await db.commit()
