"""Импорт всех ORM-моделей.

Нужен до вызова Base.metadata.create_all / Alembic, иначе таблицы
из неподключённых модулей не попадут в метаданные.
"""

from app.modules.auth import orm as auth_orm  # noqa: F401
from app.modules.files import orm as files_orm  # noqa: F401
from app.modules.materials import orm as materials_orm  # noqa: F401
from app.modules.orders import orm as orders_orm  # noqa: F401
from app.modules.printers import orm as printers_orm  # noqa: F401
from app.modules.spools import orm as spools_orm  # noqa: F401
from app.modules.users import orm as users_orm  # noqa: F401
