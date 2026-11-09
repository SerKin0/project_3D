"""Минимальный JSON-RPC-диспетчер для пакетных вызовов из SPA."""

import inspect
import logging
from typing import Any

from app.rpc import registry

logger = logging.getLogger(__name__)


class RpcError(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


async def dispatch(method: str, params: dict[str, Any] | None = None) -> Any:
    handler = registry.get(method)
    if handler is None:
        raise RpcError(-32601, f"Метод {method} не найден")
    if params is None:
        params = {}
    if not isinstance(params, dict):
        raise RpcError(-32602, "Параметры должны быть объектом")

    try:
        result = handler(**params)
        if inspect.isawaitable(result):
            result = await result
    except registry.RpcMethodError as error:
        raise RpcError(error.code, error.message) from error
    except TypeError as error:
        raise RpcError(-32602, f"Неверные параметры: {error}") from error
    except RpcError:
        raise
    except Exception as error:  # noqa: BLE001
        logger.exception("RPC method %s failed", method)
        raise RpcError(-32603, "Внутренняя ошибка метода") from error
    return result
