from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.models import VOIDED, Analysis, Note, Suggestion
from app.services.audit_guard import outside_audits
from app.services.outside_ai import FINDING_KEY

__all__ = ["count_new_outside_ai", "outside_ai_notes"]

CURRENT_FINDING = and_(Suggestion.analysis_id == Note.current_analysis_id, Suggestion.key == FINDING_KEY)


async def outside_ai_notes(db: AsyncSession, practice_id: str, first: date, after: date) -> dict[str, list[Any]]:
    rows = await db.execute(
        select(
            Note.provider_id,
            Note.id,
            Note.patient_name,
            Note.file_name,
            Note.service_date,
            Note.status,
            Note.lane,
            Note.lane_reason,
            Note.headline,
        )
        .join(Suggestion, CURRENT_FINDING)
        .where(
            Note.practice_id == practice_id,
            Note.status != VOIDED,
            outside_audits(),
            Note.service_date >= first,
            Note.service_date < after,
        )
        .order_by(Note.service_date, Note.id)
    )
    found: dict[str, list[Any]] = {}
    for row in rows.all():
        found.setdefault(row.provider_id, []).append(row)
    return found


async def count_new_outside_ai(db: AsyncSession, practice_id: str, *, since: datetime) -> int:
    if since.tzinfo is None:
        raise ValueError("since must carry a time zone")
    earlier = aliased(Suggestion)
    raised_before = (
        select(earlier.id)
        .where(earlier.note_id == Note.id, earlier.key == FINDING_KEY, earlier.created_at < since)
        .exists()
    )
    counted = await db.scalar(
        select(func.count(Note.id))
        .select_from(Analysis)
        .join(Note, Note.current_analysis_id == Analysis.id)
        .join(Suggestion, CURRENT_FINDING)
        .where(
            Analysis.finished_at >= since,
            Note.practice_id == practice_id,
            Note.status != VOIDED,
            outside_audits(),
            ~raised_before,
        )
    )
    return counted or 0
