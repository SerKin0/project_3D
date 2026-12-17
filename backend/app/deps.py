"""FastAPI-зависимости: текущий пользователь, администратор, печатник."""

from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.connection import get_db
from app.modules.users.orm import User
from app.security.session import COOKIE_NAME, resolve_session


async def get_optional_user(
    request: Request, db: AsyncSession = Depends(get_db)
) -> User | None:
    session = await resolve_session(db, request.cookies.get(COOKIE_NAME))
    if session is None:
        return None
    user = await db.get(User, session.user_id)
    if user is None or not user.is_active:
        return None
    return user


async def get_current_user(
    user: User | None = Depends(get_optional_user),
) -> User:
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Требуется вход в систему",
        )
    return user


async def require_admin(user: User = Depends(get_current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Недостаточно прав")
    return user


async def require_workshop(user: User = Depends(get_current_user)) -> User:
    """Печатник или администратор: доступ к очереди мастерской."""
    if not (user.is_admin or user.is_printer):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Доступно только печатникам и администраторам",
        )
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
AdminUser = Annotated[User, Depends(require_admin)]
WorkshopUser = Annotated[User, Depends(require_workshop)]
DbSession = Annotated[AsyncSession, Depends(get_db)]
