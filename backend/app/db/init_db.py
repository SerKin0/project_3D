"""Создание схемы, лёгкие миграции и стартовые данные."""

from sqlalchemy import func, inspect, select, text

from app.db.base import Base
from app.db.connection import SessionLocal, engine
from app.db.registry import *  # noqa: F401,F403  (регистрирует ORM-модели)
from app.modules.materials import service as materials_service
from app.modules.printers.orm import Printer
from app.modules.users.orm import ROLE_GUEST, User, normalize_roles

# Аккаунты удалённого демо-входа. Их нужно обезвредить в существующих базах:
# без этого старый администратор оставался бы в списке пользователей с
# повышенными правами.
_LEGACY_DEMO_EMAILS = {
    "student@demo.local",
    "staff@demo.local",
    "modeler@demo.local",
    "printer@demo.local",
    "admin@demo.local",
}

DEFAULT_PRINTERS = [
    {
        "name": "Сергей, домашний",
        "owner_name": "Сергей",
        "build_x": 220,
        "build_y": 220,
        "build_z": 250,
        "materials": ["PLA", "PETG", "TPU"],
        "hours_per_day": 4,
        "notes": "Домашний принтер, печать по вечерам. Уточняйте сроки.",
    },
    {
        "name": "Ваня, домашний",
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

# Колонки, которых не было в первой версии схемы. create_all не меняет
# существующие таблицы, поэтому добавляем их вручную (SQLite/Postgres).
_ADDED_COLUMNS: dict[str, dict[str, str]] = {
    "users": {
        "password_hash": "VARCHAR(255)",
        "email_verified": "BOOLEAN DEFAULT FALSE",
        "password_changed_at": "TIMESTAMP",
        "last_login_at": "TIMESTAMP",
        "roles": "JSON",
        "requested_roles": "JSON",
        "telegram_username": "VARCHAR(64)",
        "contact_email": "VARCHAR(320)",
        "contact_telegram": "VARCHAR(64)",
        "modeler_bio": "TEXT DEFAULT ''",
        "modeler_specialties": "JSON",
        "portfolio_url": "VARCHAR(512)",
    },
    "orders": {
        "price_rub": "INTEGER DEFAULT 0",
        "spool_id": "INTEGER",
        "decline_reason": "VARCHAR(40) DEFAULT ''",
        "color_map": "JSON",
        "part_map": "JSON",
    },
    "files": {
        "quantity": "INTEGER DEFAULT 1",
        "preview_key": "VARCHAR(128)",
        "colors": "JSON",
        "material": "VARCHAR(20)",
        "color": "VARCHAR(20)",
        "plates": "INTEGER DEFAULT 1",
        "parts": "JSON",
        "quality": "VARCHAR(20) DEFAULT 'standard'",
        "infill_pct": "INTEGER DEFAULT 15",
        "postprocessing": "JSON",
    },
    "spools": {
        "payout_rub": "INTEGER DEFAULT 0",
    },
    "printers": {
        "owner_id": "INTEGER",
        "manufacturer": "VARCHAR(120) DEFAULT ''",
        "technology": "VARCHAR(40) DEFAULT 'FDM'",
        "multicolor": "BOOLEAN DEFAULT FALSE",
        "multicolor_system": "VARCHAR(120) DEFAULT ''",
        "color_count": "INTEGER DEFAULT 1",
        "tool_changer": "BOOLEAN DEFAULT FALSE",
        "nozzle_count": "INTEGER DEFAULT 1",
        "max_nozzle_temp_c": "INTEGER",
        "enclosed": "BOOLEAN DEFAULT FALSE",
        "chamber_heater": "BOOLEAN DEFAULT FALSE",
        "power_w": "INTEGER DEFAULT 200",
        "electricity_price_per_kwh": "FLOAT DEFAULT 5",
        "depreciation_per_hour": "FLOAT DEFAULT 10",
        "maintenance_per_hour": "FLOAT DEFAULT 2",
        "other_per_hour": "FLOAT DEFAULT 0",
    },
}

# Колонки, которые модели больше не используют. В старых базах они остались
# NOT NULL без значения по умолчанию, и каждый INSERT падал с not-null violation.
_LEGACY_COLUMNS: dict[str, tuple[str, ...]] = {
    "orders": ("price_credits", "charged"),
    "spools": ("credits_issued",),
}


def _apply_schema_patches(sync_connection) -> None:
    inspector = inspect(sync_connection)
    tables = set(inspector.get_table_names())
    for table, columns in _ADDED_COLUMNS.items():
        if table not in tables:
            continue
        existing = {column["name"] for column in inspector.get_columns(table)}
        for name, ddl in columns.items():
            if name in existing:
                continue
            sync_connection.execute(text(f'ALTER TABLE {table} ADD COLUMN {name} {ddl}'))


def _drop_legacy_columns(sync_connection) -> None:
    inspector = inspect(sync_connection)
    tables = set(inspector.get_table_names())
    for table, columns in _LEGACY_COLUMNS.items():
        if table not in tables:
            continue
        existing = {column["name"] for column in inspector.get_columns(table)}
        for name in columns:
            if name in existing:
                sync_connection.execute(text(f"ALTER TABLE {table} DROP COLUMN {name}"))


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(_apply_schema_patches)
        await conn.run_sync(_drop_legacy_columns)

    async with SessionLocal() as session:
        # Данные из схемы v0.1: заполняем новые JSON-поля.
        legacy_users = list((await session.execute(select(User))).scalars().all())
        for user in legacy_users:
            changed = False
            if not isinstance(user.roles, list):
                user.roles = normalize_roles([user.role])
                changed = True
            if not isinstance(user.requested_roles, list):
                user.requested_roles = []
                changed = True
            if not isinstance(user.modeler_specialties, list):
                user.modeler_specialties = []
                changed = True
            if user.modeler_bio is None:
                user.modeler_bio = ""
                changed = True
            if user.email in _LEGACY_DEMO_EMAILS and not user.password_hash:
                user.is_active = False
                user.roles = [ROLE_GUEST]
                user.role = ROLE_GUEST
                user.requested_roles = []
                changed = True
            if changed:
                session.add(user)
        await session.commit()

        count = (await session.execute(select(func.count()).select_from(Printer))).scalar_one()
        if count == 0:
            for data in DEFAULT_PRINTERS:
                session.add(Printer(**data, is_active=True))
            await session.commit()
        await materials_service.seed_defaults(session)
