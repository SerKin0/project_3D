"""HTTP-контроллер авторизации."""

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.connection import get_db
from app.deps import CurrentUser
from app.modules.auth import service
from app.modules.auth.models import AuthConfigOut, DemoLoginIn, LoginIn, TelegramLoginIn
from app.modules.users.controller import me_payload
from app.modules.users.models import MeOut
from app.modules.users.orm import User
from app.security import google
from app.security.session import clear_session_cookie, set_session_cookie
from app.security.telegram import verify_telegram_login

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/config", response_model=AuthConfigOut)
async def auth_config() -> AuthConfigOut:
    return AuthConfigOut(
        app_name=settings.app_name,
        demo_mode=settings.demo_mode,
        google_enabled=settings.google_configured,
        telegram_bot_username=settings.telegram_bot_username if settings.telegram_configured else None,
        public_url=settings.public_url,
    )


@router.post("/login", response_model=MeOut)
async def email_login(
    payload: LoginIn,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> MeOut:
    try:
        user = await service.email_login(db, payload.email)
    except service.AuthError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    set_session_cookie(response, user.id)
    return MeOut(**await me_payload(db, user))


@router.post("/demo", response_model=MeOut)
async def demo_login(
    payload: DemoLoginIn,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> MeOut:
    try:
        user = await service.demo_login(db, payload.role)
    except service.AuthError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    set_session_cookie(response, user.id)
    return MeOut(**await me_payload(db, user))


@router.get("/google/start")
async def google_start() -> RedirectResponse:
    if not settings.google_configured:
        return RedirectResponse(f"{settings.public_url}/login?error=google_not_configured", status_code=303)
    return RedirectResponse(google.build_auth_url(google.make_state()), status_code=303)


@router.get("/google/callback")
async def google_callback(request: Request, db: AsyncSession = Depends(get_db)) -> RedirectResponse:
    code = request.query_params.get("code")
    state = request.query_params.get("state")
    if not code or not google.verify_state(state):
        return RedirectResponse(f"{settings.public_url}/login?error=oauth_state", status_code=303)
    try:
        token_data = await google.exchange_code(code)
        claims = await google.fetch_userinfo(token_data["access_token"])
        user = await service.google_login(db, claims)
    except Exception:
        return RedirectResponse(f"{settings.public_url}/login?error=oauth_failed", status_code=303)

    response = RedirectResponse(settings.public_url, status_code=303)
    set_session_cookie(response, user.id)
    return response


@router.post("/telegram", response_model=MeOut)
async def telegram_login(
    payload: TelegramLoginIn,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> MeOut:
    if not settings.telegram_bot_token:
        raise HTTPException(status_code=503, detail="Вход через Telegram не настроен")
    data = payload.model_dump()
    if not verify_telegram_login(data, settings.telegram_bot_token):
        raise HTTPException(status_code=403, detail="Подпись Telegram неверна или устарела")
    user = await service.telegram_login(db, data)
    set_session_cookie(response, user.id)
    return MeOut(**await me_payload(db, user))


@router.get("/me", response_model=MeOut)
async def me(user: CurrentUser, db: AsyncSession = Depends(get_db)) -> MeOut:
    return MeOut(**await me_payload(db, user))


@router.post("/logout")
async def logout(response: Response) -> dict[str, bool]:
    clear_session_cookie(response)
    return {"ok": True}
