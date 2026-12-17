"""HTTP-контроллер авторизации."""

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.connection import get_db
from app.deps import CurrentUser
from app.modules.auth import service
from app.modules.auth.models import (
    AuthConfigOut,
    LoginIn,
    PasswordChangeIn,
    RegisterIn,
    TelegramLoginIn,
)
from app.modules.users.controller import me_payload
from app.modules.users.models import MeOut
from app.modules.users.orm import User
from app.security import google
from app.security.session import (
    COOKIE_NAME,
    clear_session_cookie,
    create_session,
    revoke_session,
    set_session_cookie,
)
from app.security.telegram import verify_telegram_login

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/config", response_model=AuthConfigOut)
async def auth_config() -> AuthConfigOut:
    return AuthConfigOut(
        app_name=settings.app_name,
        registration_enabled=settings.registration_enabled,
        google_enabled=settings.google_configured,
        telegram_bot_username=settings.telegram_bot_username if settings.telegram_configured else None,
        public_url=settings.public_url,
    )


async def _start_session(db: AsyncSession, user: User, request: Request, response: Response) -> None:
    token = await create_session(db, user.id, request)
    set_session_cookie(response, token)


@router.post("/register", response_model=MeOut, status_code=201)
async def register(
    payload: RegisterIn,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> MeOut:
    try:
        user = await service.register(
            db,
            email=payload.email,
            password=payload.password,
            full_name=payload.full_name,
            request=request,
        )
    except service.AuthError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    await _start_session(db, user, request, response)
    return MeOut(**await me_payload(db, user))


@router.post("/login", response_model=MeOut)
async def email_login(
    payload: LoginIn,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> MeOut:
    try:
        user = await service.email_login(db, payload.email, payload.password, request)
    except service.AuthError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    await _start_session(db, user, request, response)
    return MeOut(**await me_payload(db, user))


@router.get("/google/start")
async def google_start() -> RedirectResponse:
    if not settings.google_configured:
        return RedirectResponse(f"{settings.public_url}/login?error=google_not_configured", status_code=303)
    state, nonce = google.make_state()
    response = RedirectResponse(google.build_auth_url(state), status_code=303)
    response.set_cookie(
        key=google.STATE_COOKIE_NAME,
        value=nonce,
        max_age=google.STATE_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/api/auth/google",
    )
    return response


def _google_error_redirect(code: str) -> RedirectResponse:
    response = RedirectResponse(f"{settings.public_url}/login?error={code}", status_code=303)
    response.delete_cookie(
        google.STATE_COOKIE_NAME,
        path="/api/auth/google",
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
    )
    return response


@router.get("/google/callback")
async def google_callback(request: Request, db: AsyncSession = Depends(get_db)) -> RedirectResponse:
    code = request.query_params.get("code")
    state = request.query_params.get("state")
    nonce = request.cookies.get(google.STATE_COOKIE_NAME)
    if not code or not google.verify_state(state, nonce):
        return _google_error_redirect("oauth_state")
    try:
        token_data = await google.exchange_code(code)
        claims = await google.fetch_userinfo(token_data["access_token"])
        user = await service.google_login(db, claims)
    except Exception:  # noqa: BLE001 — наружу отдаём только общий код ошибки
        return _google_error_redirect("oauth_failed")

    response = RedirectResponse(settings.public_url, status_code=303)
    response.delete_cookie(
        google.STATE_COOKIE_NAME,
        path="/api/auth/google",
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
    )
    await _start_session(db, user, request, response)
    return response


@router.post("/telegram", response_model=MeOut)
async def telegram_login(
    payload: TelegramLoginIn,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> MeOut:
    if not settings.telegram_bot_token:
        raise HTTPException(status_code=503, detail="Вход через Telegram не настроен")
    data = payload.model_dump()
    if not verify_telegram_login(data, settings.telegram_bot_token):
        raise HTTPException(status_code=403, detail="Подпись Telegram неверна или устарела")
    try:
        user = await service.telegram_login(db, data)
    except service.AuthError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    await _start_session(db, user, request, response)
    return MeOut(**await me_payload(db, user))


@router.get("/me", response_model=MeOut)
async def me(user: CurrentUser, db: AsyncSession = Depends(get_db)) -> MeOut:
    return MeOut(**await me_payload(db, user))


@router.post("/password")
async def change_password(
    payload: PasswordChangeIn,
    request: Request,
    user: CurrentUser,
    db: AsyncSession = Depends(get_db),
) -> dict[str, bool]:
    try:
        await service.change_password(
            db,
            user,
            current_password=payload.current_password,
            new_password=payload.new_password,
            keep_token=request.cookies.get(COOKIE_NAME),
        )
    except service.AuthError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    return {"ok": True}


@router.post("/logout")
async def logout(request: Request, response: Response, db: AsyncSession = Depends(get_db)) -> dict[str, bool]:
    await revoke_session(db, request.cookies.get(COOKIE_NAME))
    clear_session_cookie(response)
    return {"ok": True}
