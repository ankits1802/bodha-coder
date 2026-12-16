from __future__ import annotations

from fastapi import Depends, Request
from pydantic import Field

from app.api.bodies import AccessLogExportBody, Body
from app.api.responses.base import Lane
from app.api.responses.work import LaneReason, LevelGroup, QueueSort
from app.core.errors import Invalid
from app.core.text_search import MAX_SEARCH_LENGTH
from app.services.visit_folders import FOLDER_ID_LENGTH, MONTH, FolderKind
from app.services.worklists import ASSIGNED_PATTERN, DUE_SORT

__all__ = [
    "TEXT_FREE",
    "AccessLogSearchBody",
    "QueueFolderSearchBody",
    "QueuePageSearchBody",
    "QueueSearchBody",
    "TextSearchBody",
]

TYPED_TEXT_LENGTH = 200
TYPED_TEXT_PARAMS = ("q", "search", "patient", "birth_date")


class TextSearchBody(Body):
    q: str = Field(max_length=TYPED_TEXT_LENGTH)


class AccessLogSearchBody(AccessLogExportBody):
    offset: int = Field(default=0, ge=0)


class QueueSearchBody(Body):
    search: str = Field(min_length=1, max_length=MAX_SEARCH_LENGTH)
    lane: Lane | None = None
    reason: LaneReason | None = None
    provider_id: str | None = Field(default=None, max_length=36)
    group: LevelGroup | None = None
    assigned: str | None = Field(default=None, pattern=ASSIGNED_PATTERN)
    overdue: bool = False
    long_wait: bool = False
    sort: QueueSort = DUE_SORT
    project_id: str | None = Field(default=None, max_length=36)


class QueueFolderSearchBody(QueueSearchBody):
    batch: str | None = Field(default=None, max_length=36)
    by: FolderKind = MONTH


class QueuePageSearchBody(QueueSearchBody):
    batch: str | None = Field(default=None, max_length=36)
    folder: str | None = Field(default=None, max_length=FOLDER_ID_LENGTH)
    offset: int = Field(default=0, ge=0)


def refuse_typed_text(request: Request) -> None:
    named = [name for name in TYPED_TEXT_PARAMS if name in request.query_params]
    if named:
        raise Invalid(f"send {' and '.join(named)} in the body of a POST, not in the address")


TEXT_FREE = Depends(refuse_typed_text)
