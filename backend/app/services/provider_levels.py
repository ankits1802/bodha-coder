from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.codes.billing_codes import Code
from app.codes.em import is_em_code
from app.models import LEVEL_CHANGE_PURPOSE, AddendumRequest, ApprovedClaim, Suggestion
from app.services.claim_snapshots import original_billed, snapshot_codes
from app.services.finding import VISIT_KIND

__all__ = [
    "LEVEL_ROW_FIELDS",
    "LOWER",
    "RAISE",
    "LevelPair",
    "level_change",
    "level_rows",
    "provider_level_rows",
    "request_change",
    "stored_direction",
    "visit_code",
]

LEVEL_ROW_FIELDS = ("element", "needed", "shown", "met", "quotes")
LOWER, RAISE = "lower", "raise"
LevelPair = tuple[str | None, str | None]


def visit_code(codes: Sequence[Code]) -> str | None:
    return next((code.code for code in codes if code.type == "CPT" and is_em_code(code.code)), None)


def level_change(billed: Sequence[Code], approved: Sequence[Code]) -> LevelPair | None:
    before, after = visit_code(billed), visit_code(approved)
    return None if before == after else (before, after)


async def request_change(db: AsyncSession, request: AddendumRequest) -> LevelPair:
    if request.approved_claim_id is None:
        return None, None
    snapshot = await db.get_one(ApprovedClaim, request.approved_claim_id)
    return level_change(original_billed(snapshot), snapshot_codes(snapshot)) or (None, None)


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
