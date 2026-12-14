"""Личный кабинет пользователя и публичный список моделистов."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.connection import get_db
from app.deps import get_current_user
from app.modules.users import service
from app.modules.users.models import (
    MeOut,
    ModelerOut,
    ProfileUpdateIn,
    UserOut,
)
from app.modules.users.orm import User

router = APIRouter(prefix="/users", tags=["users"])
modelers_router = APIRouter(tags=["modelers"])


async def me_payload(db: AsyncSession, user: User) -> dict:
    return {
        "user": UserOut.model_validate(user),
        "stats": await service.user_stats(db, user.id),
    }


@router.get("/me", response_model=MeOut)
async def get_me(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> MeOut:
    return MeOut(**await me_payload(db, user))


@router.patch("/me", response_model=MeOut)
async def update_me(
    payload: ProfileUpdateIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MeOut:
    try:
        await service.update_profile(
            db,
            user,
            full_name=payload.full_name,
            contact_email=payload.contact_email,
            contact_telegram=payload.contact_telegram,
            modeler_bio=payload.modeler_bio,
            modeler_specialties=payload.modeler_specialties,
            portfolio_url=payload.portfolio_url,
            roles=payload.roles,
        )
    except service.UserError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    return MeOut(**await me_payload(db, user))


@modelers_router.get("/modelers", response_model=list[ModelerOut])
async def list_modelers(db: AsyncSession = Depends(get_db)) -> list[ModelerOut]:
    rows = await service.list_modelers(db)
    return [ModelerOut(**row) for row in rows]


# Обратная совместимость для старых ссылок в интерфейсе.
@router.get("/modelers", response_model=list[ModelerOut])
async def list_modelers_compat(db: AsyncSession = Depends(get_db)) -> list[ModelerOut]:
    rows = await service.list_modelers(db)
    return [ModelerOut(**row) for row in rows]


__all__ = ["modelers_router", "router"]
