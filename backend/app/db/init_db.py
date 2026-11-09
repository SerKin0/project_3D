"""Создание схемы и стартовых данных при запуске приложения."""

from sqlalchemy import func, select

from app.db.base import Base
from app.db.connection import SessionLocal, engine
from app.db.registry import *  # noqa: F401,F403  (регистрирует ORM-модели)
from app.modules.printers.orm import Printer

DEFAULT_PRINTERS = [
    {
        "name": "Сергей — домашний",
        "owner_name": "Сергей",
        "build_x": 220,
        "build_y": 220,
        "build_z": 250,
        "materials": ["PLA", "PETG", "TPU"],
        "hours_per_day": 4,
        "notes": "Домашний принтер, печать по вечерам. Уточняйте сроки.",
    },
    {
        "name": "Ваня — домашний",
        "owner_name": "Ваня",
        "build_x": 235,
        "build_y": 235,
        "build_z": 250,
        "materials": ["PLA", "PETG"],
        "hours_per_day": 8,
        "notes": "Более свободный график, можно брать срочные заказы.",
    },
    {
        "name": "Колливинг ННГУ (Наймарк)",
        "owner_name": "Колливинг",
        "build_x": 256,
        "build_y": 256,
        "build_z": 256,
        "materials": ["PLA", "PETG", "ABS", "TPU"],
        "hours_per_day": 10,
        "notes": "Университетская площадка, доступ по договорённости.",
    },
]


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with SessionLocal() as session:
        count = (await session.execute(select(func.count()).select_from(Printer))).scalar_one()
        if count == 0:
            for data in DEFAULT_PRINTERS:
                session.add(Printer(**data, is_active=True))
            await session.commit()
