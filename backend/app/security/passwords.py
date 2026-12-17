"""Хеширование и проверка паролей (scrypt из стандартной библиотеки)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import unicodedata

# N=2^15, r=8, p=3 — примерно 0,3 с на проверку и 32 МБ памяти на хеш.
_SCRYPT_N = 32_768
_SCRYPT_R = 8
_SCRYPT_P = 3
_SCRYPT_DKLEN = 32
_SCRYPT_MAXMEM = 128 * 1024 * 1024
_SALT_BYTES = 16
_ALGORITHM = "scrypt"

PASSWORD_MIN_LENGTH = 12
PASSWORD_MAX_LENGTH = 128

# Небольшой список самых распространённых паролей: дополнительная защита
# помимо проверки длины и состава.
_COMMON_PASSWORDS = frozenset(
    {
        "password",
        "password1",
        "password123",
        "password1234",
        "qwerty",
        "qwerty123",
        "qwertyuiop",
        "1234567890",
        "12345678910",
        "123456789012",
        "111111111111",
        "000000000000",
        "iloveyou",
        "admin",
        "administrator",
        "welcome",
        "letmein",
        "changeme",
        "correcthorsebatterystaple",
        "dragon",
        "monkey",
        "football",
        "baseball",
        "abc123456789",
        "qazwsxedc123",
        "trustno1",
        "sunshine",
        "princess",
        "shadow",
    }
)


def normalize_password(password: str) -> str:
    """NFKC-нормализация, чтобы одинаковые пароли хешировались одинаково."""
    return unicodedata.normalize("NFKC", password)


def validate_password(password: str, email: str | None = None) -> str:
    """Проверить политику пароля и вернуть нормализованное значение."""
    value = normalize_password(password)
    if len(value) < PASSWORD_MIN_LENGTH:
        raise ValueError(f"Пароль должен быть не короче {PASSWORD_MIN_LENGTH} символов")
    if len(value) > PASSWORD_MAX_LENGTH:
        raise ValueError(f"Пароль должен быть не длиннее {PASSWORD_MAX_LENGTH} символов")
    if not any(char.islower() for char in value):
        raise ValueError("Пароль должен содержать строчную букву")
    if not any(char.isupper() for char in value):
        raise ValueError("Пароль должен содержать заглавную букву")
    if not any(char.isdigit() for char in value):
        raise ValueError("Пароль должен содержать цифру")
    if not any(not char.isalnum() for char in value):
        raise ValueError("Пароль должен содержать специальный символ")
    lowered = value.lower()
    if lowered in _COMMON_PASSWORDS:
        raise ValueError("Этот пароль слишком распространён — выберите другой")
    if email:
        local_part = email.split("@", 1)[0].strip().lower()
        if len(local_part) >= 4 and local_part in lowered:
            raise ValueError("Пароль не должен содержать адрес почты")
    return value


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def _derive(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(
        normalize_password(password).encode("utf-8"),
        salt=salt,
        n=n,
        r=r,
        p=p,
        dklen=_SCRYPT_DKLEN,
        maxmem=_SCRYPT_MAXMEM,
    )


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(_SALT_BYTES)
    digest = _derive(password, salt, _SCRYPT_N, _SCRYPT_R, _SCRYPT_P)
    return (
        f"{_ALGORITHM}${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}"
        f"${_b64encode(salt)}${_b64encode(digest)}"
    )


def verify_password(password: str, stored_hash: str | None) -> bool:
    if not stored_hash:
        return False
    try:
        algorithm, n_raw, r_raw, p_raw, salt_raw, digest_raw = stored_hash.split("$")
        if algorithm != _ALGORITHM:
            return False
        n, r, p = int(n_raw), int(r_raw), int(p_raw)
        # Защита от повреждённых или подменённых параметров в БД.
        if n not in {2**14, 2**15, 2**16} or r != 8 or p not in {1, 2, 3}:
            return False
        salt = _b64decode(salt_raw)
        expected = _b64decode(digest_raw)
        if len(salt) != _SALT_BYTES or len(expected) != _SCRYPT_DKLEN:
            return False
        actual = _derive(password, salt, n, r, p)
    except (ValueError, TypeError, AttributeError):
        return False
    return hmac.compare_digest(actual, expected)


# Хеш-«пустышка» для выравнивания времени ответа при несуществующей почте.
_DUMMY_HASH = hash_password(secrets.token_urlsafe(32))


def verify_dummy(password: str) -> None:
    verify_password(password, _DUMMY_HASH)


def password_needs_rehash(stored_hash: str | None) -> bool:
    if not stored_hash:
        return False
    parts = stored_hash.split("$")
    if len(parts) != 6:
        return True
    return parts[0] != _ALGORITHM or parts[1:4] != [
        str(_SCRYPT_N),
        str(_SCRYPT_R),
        str(_SCRYPT_P),
    ]


__all__ = [
    "PASSWORD_MAX_LENGTH",
    "PASSWORD_MIN_LENGTH",
    "hash_password",
    "normalize_password",
    "password_needs_rehash",
    "validate_password",
    "verify_dummy",
    "verify_password",
]
