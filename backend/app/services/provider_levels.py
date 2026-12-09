from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import LEVEL_CHANGE_PURPOSE, AddendumRequest, Suggestion
from app.services.finding import VISIT_KIND

__all__ = ["LEVEL_ROW_FIELDS", "LOWER", "RAISE", "level_rows", "provider_level_rows", "stored_direction"]

LEVEL_ROW_FIELDS = ("element", "needed", "shown", "met", "quotes")
LOWER, RAISE = "lower", "raise"


def stored_direction(request: AddendumRequest) -> str | None:
    stored = request.questions[0].get("direction") if request.questions else None
    return stored if stored in (LOWER, RAISE) else None


async def level_rows(db: AsyncSession, request: AddendumRequest) -> list[dict[str, Any]] | None:
    if request.purpose != LEVEL_CHANGE_PURPOSE:
        return None
    detail = await db.scalar(
        select(Suggestion.detail).where(Suggestion.analysis_id == request.analysis_id, Suggestion.kind == VISIT_KIND)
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
