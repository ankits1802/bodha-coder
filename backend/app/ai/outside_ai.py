from __future__ import annotations

from typing import Any

from pydantic import BaseModel, field_validator

from app.ai.choices import FLAG, TEXT, valid_or

__all__ = ["OutsideAiTool"]


class OutsideAiTool(BaseModel):
    drafted: bool = False
    quote: str = ""

    @field_validator("drafted", mode="before")
    @classmethod
    def _flag_or_not_drafted(cls, value: Any) -> bool:
        return valid_or(value, FLAG, False)

    @field_validator("quote", mode="before")
    @classmethod
    def _text_or_no_quote(cls, value: Any) -> str:
        return valid_or(value, TEXT, "")
