from __future__ import annotations

from pydantic import Field

from app.api.bodies import Body

__all__ = ["TextSearchBody"]

TYPED_TEXT_LENGTH = 200


class TextSearchBody(Body):
    q: str = Field(max_length=TYPED_TEXT_LENGTH)
