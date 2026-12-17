"""Вход по почте и паролю, регистрация, Google и Telegram."""

from __future__ import annotations

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.modules.auth import throttle
from app.modules.users import service as users_service
from app.modules.users.orm import (
    ROLE_GUEST,
    User,
    normalize_roles,
    primary_role,
    utcnow,
)
from app.security.passwords import (
    hash_password,
    password_needs_rehash,
    validate_password,
    verify_dummy,
    verify_password,
)
from app.security.session import revoke_user_sessions


class AuthError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _lock_message(seconds: int) -> str:
    minutes = max(1, (seconds + 59) // 60)
    return f"Слишком много попыток входа. Повторите через {minutes} мин."


async def register(
    db: AsyncSession, *, email: str, password: str, full_name: str, request: Request
) -> User:
    if not settings.registration_enabled:
        raise AuthError("Регистрация новых пользователей отключена", 403)
    locked = await throttle.register_locked_seconds(db, request)
    if locked:
        minutes = max(1, (locked + 59) // 60)
        raise AuthError(f"Слишком много попыток регистрации. Повторите через {minutes} мин.", 429)
    # Каждая попытка регистрации расходует лимит, в том числе успешная:
    # это ограничивает массовое создание аккаунтов и дорогие scrypt-хеши.
    await throttle.record_register_failure(db, request)
    email = email.strip().lower()
    if email in settings.admin_email_list:
        raise AuthError(
            "Для этой почты вход через Google или создание администратором", 403
        )
    try:
        validate_password(password, email)
    except ValueError as error:
        raise AuthError(str(error), 422) from error

    existing = (
        await db.execute(select(User).where(User.email == email))
    ).scalar_one_or_none()
    if existing is not None:
        raise AuthError("Аккаунт с такой почтой уже существует. Войдите.", 409)

    name = " ".join(full_name.split())[:255] or email.split("@", 1)[0]
    roles = normalize_roles([ROLE_GUEST])
    user = User(
        email=email,
        full_name=name,
        password_hash=hash_password(password),
        email_verified=False,
        password_changed_at=utcnow(),
        role=primary_role(roles),
        roles=roles,
        requested_roles=[],
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError as error:
        await db.rollback()
        raise AuthError("Аккаунт с такой почтой уже существует. Войдите.", 409) from error
    await db.refresh(user)
    return user


async def email_login(db: AsyncSession, email: str, password: str, request: Request) -> User:
    email = email.strip().lower()
    locked = await throttle.login_locked_seconds(db, request, email)
    if locked:
        raise AuthError(_lock_message(locked), 429)

    user = (
        await db.execute(select(User).where(User.email == email))
    ).scalar_one_or_none()
    if user is None or not user.password_hash:
        # Тратим столько же времени, сколько на реальную проверку, чтобы по
        # времени ответа нельзя было определить, есть ли такая почта.
        verify_dummy(password)
        await throttle.record_login_failure(db, request, email)
        raise AuthError("Неверная почта или пароль", 401)

    if not verify_password(password, user.password_hash):
        await throttle.record_login_failure(db, request, email)
        raise AuthError("Неверная почта или пароль", 401)

    if not user.is_active:
        raise AuthError("Аккаунт заблокирован. Напишите администратору", 403)

    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    user.last_login_at = utcnow()
    await db.commit()
    await throttle.reset_login_failures(db, email)
    return user


async def google_login(db: AsyncSession, claims: dict) -> User:
    sub = claims.get("sub")
    if not sub:
        raise AuthError("Google не передал идентификатор пользователя", 401)
    email = (claims.get("email") or "").strip().lower() or None
    if claims.get("email_verified") is not True or not email:
        raise AuthError("Google не подтвердил адрес почты", 403)
    try:
        user = await users_service.get_or_create_user(
            db,
            email=email,
            full_name=claims.get("name") or "",
            avatar_url=claims.get("picture"),
            google_sub=str(sub),
            email_verified=True,
        )
    except users_service.UserError as error:
        raise AuthError(error.message, error.status_code) from error
    if not user.is_active:
        raise AuthError("Аккаунт заблокирован. Напишите администратору", 403)
    user.last_login_at = utcnow()
    await db.commit()
    return user


async def telegram_login(db: AsyncSession, payload: dict) -> User:
    telegram_id = int(payload["id"])
    first_name = str(payload.get("first_name") or "").strip()
    last_name = str(payload.get("last_name") or "").strip()
    username = str(payload.get("username") or "").strip()
    full_name = " ".join(part for part in (first_name, last_name) if part) or username or "Пользователь Telegram"
    try:
        user = await users_service.get_or_create_user(
            db,
            full_name=full_name,
            avatar_url=payload.get("photo_url"),
            telegram_id=telegram_id,
            telegram_username=username or None,
        )
    except users_service.UserError as error:
        raise AuthError(error.message, error.status_code) from error
    if not user.is_active:
        raise AuthError("Аккаунт заблокирован. Напишите администратору", 403)
    user.last_login_at = utcnow()
    await db.commit()
    return user


async def change_password(
    db: AsyncSession,
    user: User,
    *,
    current_password: str,
    new_password: str,
    keep_token: str | None,
) -> User:
    if user.password_hash:
        if not current_password or not verify_password(current_password, user.password_hash):
            raise AuthError("Текущий пароль неверен", 400)
    try:
        validate_password(new_password, user.email)
    except ValueError as error:
        raise AuthError(str(error), 422) from error
    if user.password_hash and verify_password(new_password, user.password_hash):
        raise AuthError("Новый пароль должен отличаться от текущего", 422)
    user.password_hash = hash_password(new_password)
    user.password_changed_at = utcnow()
    await db.commit()
    # Все остальные сессии отзываются: смена пароля завершает чужой доступ.
    await revoke_user_sessions(db, user.id, keep_token=keep_token)
    return user


async def find_user(db: AsyncSession, user_id: int) -> User | None:
    return (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
