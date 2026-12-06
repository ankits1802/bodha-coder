from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Decision, Note, NoteReturn, User
from app.services.finding import Finding

__all__ = ["open_return", "return_records", "undecided_items"]


async def open_return(db: AsyncSession, note: Note) -> NoteReturn | None:
    if note.returned_at is None:
        return None
    return await db.scalar(
        select(NoteReturn).where(NoteReturn.note_id == note.id).order_by(NoteReturn.created_at.desc()).limit(1)
    )


async def undecided_items(db: AsyncSession, note: Note, findings: Iterable[Finding]) -> list[str]:
    opened = await open_return(db, note)
    if opened is None or note.returned_at is None:
        return []
    present = {finding.key for finding in findings}
    decided = set(
        await db.scalars(
            select(Decision.suggestion_key).where(Decision.note_id == note.id, Decision.created_at > note.returned_at)
        )
    )
    return [key for key in opened.finding_keys if key in present and key not in decided]


async def return_records(db: AsyncSession, note_id: str) -> list[dict[str, Any]]:
    rows = await db.execute(
        select(NoteReturn, User.name)
        .outerjoin(User, User.id == NoteReturn.actor_id)
        .where(NoteReturn.note_id == note_id)
        .order_by(NoteReturn.created_at, NoteReturn.id)
    )
    return [
        {
            "reason": row.reason,
            "note": row.note,
            "by": name,
            "role": row.actor_role,
            "at": row.created_at.isoformat(),
            "flag_reason": row.flag_reason,
        }
        for row, name in rows.tuples()
    ]
