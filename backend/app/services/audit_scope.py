from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.codes.billing_codes import Code
from app.models import VOIDED, Note, NoteChange, utcnow
from app.models.quality import AuditProject
from app.services.audit_log import SystemActor, record_system_access
from app.services.audit_projects import may_be_in_scope
from app.services.note_change_history import record_note_change
from app.services.placement import locked_visit_partners, refresh_placements
from app.services.round_members import leave_if_moved

__all__ = ["OUTSIDE_CODES", "SCOPE_ACTOR", "SET_ASIDE", "outside_codes_count", "set_aside_outside_codes"]

OUTSIDE_CODES = "billed outside the project's codes"
SET_ASIDE = "set aside outside the project's codes"
SCOPE_ACTOR = SystemActor("bodha-project-codes", "Bodha")
READY, READING = "ready", "reading"


async def set_aside_outside_codes(db: AsyncSession, note: Note, billed: tuple[Code, ...]) -> bool:
    project = await db.get(AuditProject, note.project_id) if note.project_id else None
    if project is None or note.status != READING or may_be_in_scope(project, billed):
        return False
    if await _set_aside_before(db, note.id):
        return False
    partners = await locked_visit_partners(db, [note])
    record_note_change(db, None, note, "status", old=note.status, new=VOIDED, reason=OUTSIDE_CODES)
    note.status, note.status_before_void = VOIDED, READY
    note.voided_at, note.voided_by, note.void_reason = utcnow(), None, OUTSIDE_CODES
    record_system_access(db, SCOPE_ACTOR, note.practice_id, SET_ASIDE, note_id=note.id)
    await leave_if_moved(db, note, None)
    await refresh_placements(db, partners)
    return True


async def _set_aside_before(db: AsyncSession, note_id: str) -> bool:
    found = select(NoteChange.id).where(
        NoteChange.note_id == note_id,
        NoteChange.field == "status",
        NoteChange.new_value == VOIDED,
        NoteChange.reason == OUTSIDE_CODES,
    )
    return await db.scalar(found.limit(1)) is not None


async def outside_codes_count(db: AsyncSession, project_id: str) -> int:
    found = select(func.count(Note.id)).where(
        Note.project_id == project_id,
        Note.status == VOIDED,
        Note.void_reason == OUTSIDE_CODES,
        Note.voided_by.is_(None),
    )
    return await db.scalar(found) or 0
