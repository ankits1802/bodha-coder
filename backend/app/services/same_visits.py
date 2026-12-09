from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import ColumnElement, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import hold_transaction_lock
from app.models import VOIDED, Note, NoteChange
from app.services.remittance_matching import same_patient

__all__ = [
    "SEPARATE_VISITS",
    "SameVisit",
    "Visit",
    "lock_visit",
    "open_same_visits",
    "same_day_notes",
    "same_visit_partners",
    "visit_held",
    "visit_of",
]

SEPARATE_VISITS = "separate_visit"
READY = "ready"
LOCK_NAME = "visit:{practice}:{provider}:{day}"


@dataclass(frozen=True, slots=True)
class Visit:
    provider_id: str | None
    service_date: date | None
    patient_name: str | None
    birth_date: date | None = None


@dataclass(frozen=True, slots=True)
class SameVisit:
    id: str
    provider_id: str
    service_date: date
    file_name: str
    status: str
    uploaded_at: datetime
    patient_name: str | None
    birth_date: date | None

    def sees(self, visit: Visit) -> bool:
        return same_patient(self.patient_name, self.birth_date, visit.patient_name, visit.birth_date)


def visit_of(note: Note) -> Visit:
    return Visit(note.provider_id, note.service_date, note.patient_name, note.patient_birth_date)


async def same_day_notes(db: AsyncSession, practice_id: str, visits: Sequence[Visit]) -> list[list[SameVisit]]:
    days = sorted({visit.service_date for visit in visits if visit.service_date and visit.patient_name})
    if not days:
        return [[] for _ in visits]
    rows = await _live_notes(db, Note.practice_id == practice_id, Note.service_date.in_(days))
    return [[row for row in rows if row.service_date == visit.service_date and row.sees(visit)] for visit in visits]


async def visit_held(db: AsyncSession, practice_id: str, visit: Visit) -> bool:
    if not visit.provider_id or visit.service_date is None or not visit.patient_name:
        return False
    rows = await _live_notes(
        db,
        Note.practice_id == practice_id,
        Note.provider_id == visit.provider_id,
        Note.service_date == visit.service_date,
    )
    return any(row.sees(visit) for row in rows)


async def open_same_visits(db: AsyncSession, note: Note) -> list[SameVisit]:
    if note.current_analysis_id is None or note.status == VOIDED or not note.patient_name:
        return []
    same = [row for row in await _read_neighbours(db, note) if row.sees(visit_of(note))]
    if not same:
        return []
    separate = await _separated(db, note.id)
    return [row for row in same if row.id not in separate]


async def same_visit_partners(db: AsyncSession, note: Note) -> list[Note]:
    if not note.patient_name:
        return []
    ids = [row.id for row in await _read_neighbours(db, note) if row.status == READY and row.sees(visit_of(note))]
    if not ids:
        return []
    locked = (
        select(Note)
        .where(Note.id.in_(ids), Note.status == READY)
        .order_by(Note.id)
        .with_for_update(skip_locked=True)
        .execution_options(populate_existing=True)
    )
    return list((await db.scalars(locked)).all())


async def lock_visit(db: AsyncSession, note: Note) -> None:
    name = LOCK_NAME.format(practice=note.practice_id, provider=note.provider_id, day=note.service_date.isoformat())
    await hold_transaction_lock(db, name)


async def _read_neighbours(db: AsyncSession, note: Note) -> list[SameVisit]:
    return await _live_notes(
        db,
        Note.practice_id == note.practice_id,
        Note.provider_id == note.provider_id,
        Note.service_date == note.service_date,
        Note.id != note.id,
        Note.current_analysis_id.is_not(None),
    )


async def _live_notes(db: AsyncSession, *conditions: ColumnElement[bool]) -> list[SameVisit]:
    rows = await db.execute(
        select(
            Note.id,
            Note.provider_id,
            Note.service_date,
            Note.file_name,
            Note.status,
            Note.created_at,
            Note.patient_name,
            Note.patient_birth_date,
        )
        .where(*conditions, Note.status != VOIDED, Note.patient_name.is_not(None))
        .order_by(Note.created_at, Note.id)
    )
    return [SameVisit(*row) for row in rows.tuples()]


async def _separated(db: AsyncSession, note_id: str) -> set[str]:
    rows = await db.scalars(
        select(NoteChange.new_value).where(NoteChange.note_id == note_id, NoteChange.field == SEPARATE_VISITS)
    )
    return {value for value in rows.all() if value}
