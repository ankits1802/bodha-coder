from __future__ import annotations

from fastapi import Depends, Request
from pydantic import Field

from app.api.bodies import AccessLogExportBody, Body
from app.core.errors import Invalid

__all__ = ["TEXT_FREE", "AccessLogSearchBody", "TextSearchBody"]

TYPED_TEXT_LENGTH = 200
TYPED_TEXT_PARAMS = ("q", "search", "patient", "birth_date")


class TextSearchBody(Body):
    q: str = Field(max_length=TYPED_TEXT_LENGTH)


class AccessLogSearchBody(AccessLogExportBody):
    offset: int = Field(default=0, ge=0)


def refuse_typed_text(request: Request) -> None:
    named = [name for name in TYPED_TEXT_PARAMS if name in request.query_params]
    if named:
        raise Invalid(f"send {' and '.join(named)} in the body of a POST, not in the address")


TEXT_FREE = Depends(refuse_typed_text)
