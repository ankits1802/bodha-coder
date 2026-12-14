from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.contracts import BILLED_SOURCE, PERSON_SOURCE, SETTING_SOURCE, VisitTypeSource
from app.codes.billing_codes import Code
from app.codes.em import is_em_code, visit_type_of
from app.models import Note, NoteChange

__all__ = [
    "CHOSEN_AT_UPLOAD",
    "FROM_BILLED",
    "VISIT_TYPE_READ",
    "BilledVisitType",
    "VisitTypeChoice",
    "billed_visit_type",
    "follow_billed_codes",
    "typed_by_hand",
    "upload_visit_type",
    "visit_type_records",
    "visit_type_source",
]

FIELD = "visit_type"
FROM_BILLED = "from billed code {code}"
FROM_BILLED_START = FROM_BILLED.split("{", 1)[0]
CHOSEN_AT_UPLOAD = "chosen at upload"
VISIT_TYPE_READ = "visit_type"


@dataclass(frozen=True)
class BilledVisitType:
    visit_type: str
    code: str


@dataclass(frozen=True)
class VisitTypeChoice:
    visit_type: str
    reason: str | None = None


def billed_visit_type(billed: Iterable[Code]) -> BilledVisitType | None:
    visit = next((code.code for code in billed if code.type == "CPT" and is_em_code(code.code)), None)
    found = visit_type_of(visit) if visit else None
    return BilledVisitType(found, visit) if found and visit else None


def upload_visit_type(chosen: str | None, batch: str, billed: Iterable[Code]) -> VisitTypeChoice:
    if chosen:
        return VisitTypeChoice(chosen, CHOSEN_AT_UPLOAD)
    found = billed_visit_type(billed)
    if found is None or found.visit_type == batch:
        return VisitTypeChoice(batch)
    return VisitTypeChoice(found.visit_type, FROM_BILLED.format(code=found.code))


def visit_type_records(note: Note, choice: VisitTypeChoice, *, batch: str, user_id: str | None) -> list[NoteChange]:
    if choice.reason is None:
        return []
    actor = user_id if choice.reason == CHOSEN_AT_UPLOAD else None
    if choice.reason == CHOSEN_AT_UPLOAD and actor is None:
        return []
    return [_change(note.id, actor, old=batch, new=choice.visit_type, reason=choice.reason)]


async def typed_by_hand(db: AsyncSession, note_id: str) -> bool:
    found = await db.scalar(
        select(NoteChange.id)
        .where(NoteChange.note_id == note_id, NoteChange.field == FIELD, NoteChange.actor_id.is_not(None))
        .limit(1)
    )
    return found is not None


async def visit_type_source(db: AsyncSession, note_id: str) -> VisitTypeSource:
    latest = await db.scalar(
        select(NoteChange)
        .where(NoteChange.note_id == note_id, NoteChange.field == FIELD)
        .order_by(NoteChange.created_at.desc(), NoteChange.id.desc())
        .limit(1)
    )
    if latest is None:
        return SETTING_SOURCE
    if latest.actor_id is not None:
        return PERSON_SOURCE
    return BILLED_SOURCE if (latest.reason or "").startswith(FROM_BILLED_START) else SETTING_SOURCE


async def follow_billed_codes(db: AsyncSession, note: Note, billed: Iterable[Code]) -> bool:
    found = billed_visit_type(billed)
    if found is None or found.visit_type == note.visit_type or await typed_by_hand(db, note.id):
        return False
    reason = FROM_BILLED.format(code=found.code)
    db.add(_change(note.id, None, old=note.visit_type, new=found.visit_type, reason=reason))
    note.visit_type = found.visit_type
    return True


def _change(note_id: str, actor_id: str | None, *, old: str, new: str, reason: str) -> NoteChange:
    return NoteChange(note_id=note_id, actor_id=actor_id, field=FIELD, old_value=old, new_value=new, reason=reason)
