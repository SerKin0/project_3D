"""Создать администратора или задать ему пароль.

Запуск из каталога ``backend``::

    python scripts/create_admin.py --email admin@example.com

Пароль запрашивается интерактивно (или передаётся через переменную окружения
``ADMIN_PASSWORD``). Демо-входа больше нет, поэтому первый администратор
создаётся только этим явным действием.
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from app.db.connection import SessionLocal, engine  # noqa: E402
from app.db.init_db import init_db  # noqa: E402
from app.modules.users.orm import (  # noqa: E402
    ROLE_ADMIN,
    User,
    normalize_roles,
    primary_role,
)
from app.security.passwords import hash_password, validate_password  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Создать администратора сервиса")
    parser.add_argument("--email", required=True, help="Адрес почты администратора")
    parser.add_argument("--name", default="", help="Отображаемое имя")
    return parser.parse_args()


async def main() -> int:
    args = parse_args()
    email = args.email.strip().lower()
    password = os.environ.get("ADMIN_PASSWORD")
    if not password:
        password = getpass.getpass("Пароль администратора: ")
        confirmation = getpass.getpass("Повторите пароль: ")
        if password != confirmation:
            print("Пароли не совпадают", file=sys.stderr)
            return 1
    try:
        validate_password(password, email)
    except ValueError as error:
        print(f"Пароль не подходит: {error}", file=sys.stderr)
        return 1

    await init_db()
    async with SessionLocal() as session:
        user = (
            await session.execute(select(User).where(User.email == email))
        ).scalar_one_or_none()
        if user is None:
            roles = normalize_roles([ROLE_ADMIN])
            user = User(
                email=email,
                full_name=args.name.strip()[:255] or email.split("@", 1)[0],
                password_hash=hash_password(password),
                email_verified=True,
                role=primary_role(roles),
                roles=roles,
                requested_roles=[],
                is_active=True,
            )
            session.add(user)
            action = "создан"
        else:
            roles = normalize_roles([*(user.roles or []), ROLE_ADMIN])
            user.password_hash = hash_password(password)
            user.email_verified = True
            user.role = primary_role(roles)
            user.roles = roles
            user.requested_roles = []
            user.is_active = True
            session.add(user)
            action = "обновлён"
        await session.commit()
        await session.refresh(user)
        print(f"Администратор {email} {action} (id={user.id})")
    await engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
