from __future__ import annotations

from pydantic import Field

from app.api.bodies import Body

__all__ = ["DriveConnectBody"]

CODE_LENGTH = 2048


class DriveConnectBody(Body):
    code: str = Field(min_length=1, max_length=CODE_LENGTH)
