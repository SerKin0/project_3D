"""Pydantic-схемы рабочего места печатника."""

from pydantic import BaseModel, Field


class AcceptIn(BaseModel):
    printer_id: int
    comment: str = Field("", max_length=2000)


class FinishIn(BaseModel):
    comment: str = Field("", max_length=2000)


class DeclineIn(BaseModel):
    reason: str = Field(..., max_length=40)
    comment: str = Field("", max_length=2000)


class CommentIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)


class DeclineReasonOut(BaseModel):
    code: str
    label: str
