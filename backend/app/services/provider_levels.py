from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import LEVEL_CHANGE_PURPOSE, AddendumRequest, Suggestion

__all__ = ["LEVEL_ROW_FIELDS", "level_rows", "provider_level_rows"]

LEVEL_ROW_FIELDS = ("element", "needed", "shown", "met", "quotes")
VISIT_LEVEL_KIND = "em"


async def level_rows(db: AsyncSession, request: AddendumRequest) -> list[dict[str, Any]] | None:
    if request.purpose != LEVEL_CHANGE_PURPOSE:
        return None
    detail = await db.scalar(
        select(Suggestion.detail).where(
            Suggestion.analysis_id == request.analysis_id, Suggestion.kind == VISIT_LEVEL_KIND
        )
    )
    return provider_level_rows(detail or {})


def provider_level_rows(detail: dict[str, Any]) -> list[dict[str, Any]]:
    rows = detail.get("levels")
    if not isinstance(rows, list):
        return []
    return [_row(row) for row in rows if isinstance(row, dict) and row.get("element")]


def _row(row: dict[str, Any]) -> dict[str, Any]:
    kept = {field: row.get(field) for field in LEVEL_ROW_FIELDS}
    return {**kept, "quotes": [str(quote) for quote in kept["quotes"] or []]}
