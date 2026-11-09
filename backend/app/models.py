"""Конверт RPC-запроса."""

from typing import Any

from pydantic import BaseModel, Field


class RpcRequest(BaseModel):
    method: str
    params: dict[str, Any] = Field(default_factory=dict)


class RpcCall(BaseModel):
    id: str | int | None = None
    method: str
    params: dict[str, Any] = Field(default_factory=dict)


class RpcBatchRequest(BaseModel):
    calls: list[RpcCall] = Field(default_factory=list, max_length=20)
