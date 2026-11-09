"""Личный кабинет пользователя."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.connection import get_db
from app.deps import get_current_user
from app.modules.users import service
from app.modules.users.models import MeOut, ProfileUpdateIn, TransactionOut, UserOut
from app.modules.users.orm import User

router = APIRouter(prefix="/users", tags=["users"])


async def me_payload(db: AsyncSession, user: User) -> dict:
    return {
        "user": UserOut.model_validate(user),
        "balance_credits": await service.balance_credits(db, user.id),
        "quota": await service.quota_info(db, user),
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
        await service.update_profile(db, user, payload.full_name)
    except service.UserError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    return MeOut(**await me_payload(db, user))


@router.get("/me/transactions", response_model=list[TransactionOut])
async def my_transactions(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> list[TransactionOut]:
    rows = await service.transactions(db, user.id)
    return [TransactionOut.model_validate(row) for row in rows]
