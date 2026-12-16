from __future__ import annotations

from pydantic import BaseModel

__all__ = ["OutsideAiTool"]


class OutsideAiTool(BaseModel):
    drafted: bool = False
    quote: str = ""
