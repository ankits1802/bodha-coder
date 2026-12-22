from __future__ import annotations

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.roles import NOTE_READERS
from app.models import Note, PracticeMembership, User
from app.models.notes import QUEUE_STATUSES
from app.services.assignment import ASSIGNED, ASSIGNEE_FIELD, NOBODY
from app.services.audit_log import record_system_access
from app.services.auto_assignment import ASSIGNER, assign_on_placement
from app.services.memberships import ACTIVE, LIVE
from app.services.note_change_history import record_note_change

__all__ = ["RELEASE_BATCH", "RELEASE_DETAIL", "release_notes_of_people_gone"]

RELEASE_BATCH = 200
RELEASE_DETAIL = f"to {NOBODY}: the person can no longer review notes here"


async def release_notes_of_people_gone(db: AsyncSession, *, batch: int = RELEASE_BATCH) -> int:
    released = 0
    for practice_id in await _practices(db):
        released += await _release(db, practice_id, batch)
        await db.commit()
    return released


async def _practices(db: AsyncSession) -> list[str]:
    found = await db.scalars(select(Note.practice_id).where(*_left_behind()).distinct().order_by(Note.practice_id))
    return list(found.all())


async def _release(db: AsyncSession, practice_id: str, batch: int) -> int:
    query = select(Note).where(Note.practice_id == practice_id, *_left_behind())
    query = query.order_by(Note.due_at, Note.id).limit(batch).with_for_update(of=Note, skip_locked=True)
    notes = list((await db.scalars(query)).all())
    for note in notes:
        record_note_change(db, None, note, ASSIGNEE_FIELD, old=note.assigned_to, new=None)
        record_system_access(db, ASSIGNER, practice_id, ASSIGNED, note_id=note.id, detail=RELEASE_DETAIL)
        note.assigned_to = None
        await db.flush()
        await assign_on_placement(db, note)
    return len(notes)


def _left_behind() -> tuple:
    can_review = exists().where(
        PracticeMembership.user_id == Note.assigned_to,
        PracticeMembership.practice_id == Note.practice_id,
        LIVE,
        PracticeMembership.status == ACTIVE,
        PracticeMembership.role.in_(NOTE_READERS),
        User.id == PracticeMembership.user_id,
        User.status == ACTIVE,
    )
    return Note.assigned_to.is_not(None), Note.status.in_(QUEUE_STATUSES), ~can_review
