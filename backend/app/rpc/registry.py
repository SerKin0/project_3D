"""Реестр RPC-методов в стиле tea-app: @registry.register("domain.method")."""

from collections.abc import Callable
from typing import Any

Handler = Callable[..., Any]

_handlers: dict[str, Handler] = {}


class RpcMethodError(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def register(name: str) -> Callable[[Handler], Handler]:
    def decorator(handler: Handler) -> Handler:
        if name in _handlers:
            raise RuntimeError(f"RPC-метод {name} уже зарегистрирован")
        _handlers[name] = handler
        return handler

    return decorator


def get(name: str) -> Handler | None:
    return _handlers.get(name)


def names() -> list[str]:
    return sorted(_handlers)
