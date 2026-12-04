from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sqlalchemy import select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import VOIDED, Analysis, Note
from app.services.copied_text import mark_crossings
from app.services.passage_index import index_note

__all__ = ["BackfillCursor", "backfill_note", "backfill_page"]


@dataclass(frozen=True)
class BackfillCursor:
    service_date: date
    note_id: str


async def backfill_page(
    db: AsyncSession, *, since: date, cursor: BackfillCursor | None, limit: int, practice_id: str | None = None
) -> list[BackfillCursor]:
    query = select(Note.service_date, Note.id).where(Note.status != VOIDED, Note.service_date >= since)
    if practice_id is not None:
        query = query.where(Note.practice_id == practice_id)
    if cursor is not None:
        query = query.where(tuple_(Note.service_date, Note.id) > tuple_(cursor.service_date, cursor.note_id))
    rows = await db.execute(query.order_by(Note.service_date, Note.id).limit(limit))
    return [BackfillCursor(*found) for found in rows.all()]


async def backfill_note(db: AsyncSession, note_id: str) -> bool:
    note = await db.get_one(Note, note_id)
    indexed = await index_note(db, note)
    if indexed is not None:
        read_at = await db.scalar(select(Analysis.finished_at).where(Analysis.id == note.current_analysis_id))
        await mark_crossings(db, note.id, at=read_at or note.created_at)
    await db.commit()
    return indexed is not None
