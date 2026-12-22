from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AddendumRequest, Analysis, Note, NoteChange, Suggestion
from app.models.review_audit import QUESTIONS_PURPOSE
from app.services.finding import VISIT_KIND, Finding
from app.services.note_change_history import record_note_change
from app.services.routing import critical_risks, level_too_high
from app.services.standing_choices import finding_from

__all__ = [
    "ASKED_BY_COMPLIANCE",
    "carry_clearance",
    "clear_note",
    "clearance_holds",
    "end_clearance",
    "return_unanswered",
]

ASKED_BY_COMPLIANCE = "Asked the provider for an addendum"
UNANSWERED = "The provider did not answer compliance"
FLAG_FIELD = "flag"
ADDENDUM_READ = "addendum"
AUTOMATIC_KINDS = (VISIT_KIND, "audit_risk")


def clear_note(note: Note, person_id: str) -> None:
    note.compliance_cleared_by, note.compliance_cleared_analysis_id = person_id, note.current_analysis_id


def end_clearance(note: Note) -> None:
    note.compliance_cleared_by, note.compliance_cleared_analysis_id = None, None


async def clearance_holds(db: AsyncSession, note: Note, findings: Sequence[Finding]) -> bool:
    if note.compliance_cleared_by is None or note.compliance_cleared_analysis_id is None:
        return False
    if note.compliance_cleared_analysis_id == note.current_analysis_id:
        return True
    seen = await _seen_by_compliance(db, note.compliance_cleared_analysis_id)
    risks = {item.key for item in critical_risks(findings)}
    return _same_level(seen, findings) and risks <= {item.key for item in critical_risks(seen)}


async def carry_clearance(db: AsyncSession, note: Note, findings: Sequence[Finding]) -> None:
    if note.compliance_cleared_analysis_id is None or note.current_analysis_id is None:
        return
    reading = await db.get_one(Analysis, note.current_analysis_id)
    if reading.reason != ADDENDUM_READ:
        return
    if _same_level(await _seen_by_compliance(db, note.compliance_cleared_analysis_id), findings):
        note.compliance_cleared_analysis_id = note.current_analysis_id


async def return_unanswered(db: AsyncSession, note: Note, request: AddendumRequest) -> None:
    asked_by = request.sent_by if request.purpose == QUESTIONS_PURPOSE else None
    if asked_by is None or note.compliance_cleared_by != asked_by:
        return
    end_clearance(note)
    changes = await db.scalars(
        select(NoteChange)
        .where(NoteChange.note_id == note.id, NoteChange.field == FLAG_FIELD)
        .order_by(NoteChange.created_at.desc(), NoteChange.id.desc())
        .limit(2)
    )
    lifted, *before = changes.all() or [None]
    if lifted is None or lifted.reason != ASKED_BY_COMPLIANCE or not before or note.flag_reason is not None:
        return
    note.flag_reason, note.flagged_by = lifted.old_value, before[0].actor_id
    record_note_change(db, None, note, FLAG_FIELD, old=None, new=lifted.old_value, reason=UNANSWERED)


def _same_level(seen: Sequence[Finding], findings: Sequence[Finding]) -> bool:
    now = level_too_high(findings)
    if now is None:
        return True
    earlier = level_too_high(seen)
    return earlier is not None and (earlier.code_before, earlier.code_after) == (now.code_before, now.code_after)


async def _seen_by_compliance(db: AsyncSession, analysis_id: str) -> list[Finding]:
    rows = await db.scalars(
        select(Suggestion).where(Suggestion.analysis_id == analysis_id, Suggestion.kind.in_(AUTOMATIC_KINDS))
    )
    return [finding_from(row) for row in rows]
