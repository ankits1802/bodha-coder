from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.ai.contracts import ModelReply

__all__ = [
    "ModelError",
    "ModelNotConfigured",
    "ModelRateLimited",
    "ModelRefused",
    "ModelRequestRejected",
    "ModelTooLong",
    "ModelUnavailable",
    "spent_replies",
]


class ModelError(Exception):
    def __init__(self, message: str, *, status: int | None = None, spent: tuple[ModelReply, ...] = ()) -> None:
        super().__init__(message)
        self.status = status
        self.spent = spent


class ModelNotConfigured(ModelError):
    pass


class ModelUnavailable(ModelError):
    pass


class ModelRateLimited(ModelUnavailable):
    pass


class ModelRequestRejected(ModelError):
    pass


class ModelRefused(ModelError):
    pass


class ModelTooLong(ModelRequestRejected):
    pass


def spent_replies(error: BaseException) -> tuple[ModelReply, ...]:
    return error.spent if isinstance(error, ModelError) else ()
