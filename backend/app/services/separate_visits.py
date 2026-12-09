from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Actor
from app.core.errors import Conflict, NotFound
from app.models import Note
from app.services.audit_log import record_access
from app.services.note_change_history import record_note_change
from app.services.note_voids import given_reason
from app.services.placement import refresh_placements
from app.services.round_members import lock_open_rounds
from app.services.same_visits import SEPARATE_VISITS, open_same_visits

__all__ = ["CONFIRMED_ACTION", "NOT_SAME_VISIT", "confirm_separate_visits"]

CONFIRMED_ACTION = "confirmed separate visits"
NOT_SAME_VISIT = "these notes are not waiting on a same-visit decision"


async def confirm_separate_visits(db: AsyncSession, actor: Actor, note_id: str, other_id: str, reason: str) -> None:
    why = given_reason(reason)
    note, other = await _locked_pair(db, actor, note_id, other_id)
    if other.id not in {row.id for row in await open_same_visits(db, note)}:
        raise Conflict(NOT_SAME_VISIT)
    record_note_change(db, actor, note, SEPARATE_VISITS, old=None, new=other.id, reason=why)
    record_note_change(db, actor, other, SEPARATE_VISITS, old=None, new=note.id, reason=why)
    record_access(db, actor, CONFIRMED_ACTION, note_id=note.id, detail=f"with note {other.id}")
    await db.flush()
    pair = sorted((note, other), key=lambda item: item.id)
    await lock_open_rounds(db, [item.id for item in pair])
    await refresh_placements(db, pair)
    await db.commit()


async def _locked_pair(db: AsyncSession, actor: Actor, note_id: str, other_id: str) -> tuple[Note, Note]:
    if note_id == other_id:
        raise Conflict(NOT_SAME_VISIT)
    query = (
        select(Note)
        .where(Note.practice_id == actor.practice_id, Note.id.in_((note_id, other_id)))
        .order_by(Note.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    found = {note.id: note for note in (await db.scalars(query)).all()}
    if note_id not in found or other_id not in found:
        raise NotFound("note not found")
    return found[note_id], found[other_id]
