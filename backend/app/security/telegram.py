"""Проверка подписи Telegram Login Widget."""

import hashlib
import hmac
import time


def verify_telegram_login(payload: dict, bot_token: str, max_age_seconds: int = 600) -> bool:
    """payload: данные виджета вместе с hash. Проверяем подпись и свежесть auth_date."""
    received_hash = str(payload.get("hash") or "")
    if len(received_hash) != 64:
        return False

    data = {key: value for key, value in payload.items() if key != "hash" and value is not None}
    check_string = "\n".join(f"{key}={data[key]}" for key in sorted(data))
    secret = hashlib.sha256(bot_token.encode("utf-8")).digest()
    expected = hmac.new(secret, check_string.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, received_hash):
        return False

    try:
        auth_date = int(payload.get("auth_date") or 0)
    except (TypeError, ValueError):
        return False
    now = time.time()
    return auth_date > 0 and auth_date <= now + 300 and (now - auth_date) <= max_age_seconds
