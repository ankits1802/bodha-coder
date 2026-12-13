from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import ColumnElement, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import hold_transaction_lock
from app.models import VOIDED, Analysis, Note, NoteChange
from app.models.tables import AUDITED
from app.services.remittance_matching import same_patient
from app.services.routing import SAME_VISIT_LANE_REASON

__all__ = [
    "READ_STATUSES",
    "SEPARATE_VISITS",
    "SameVisit",
    "Visit",
    "held_note_ids",
    "lock_visit",
    "open_same_visits",
    "open_same_visits_of",
    "same_day_notes",
    "same_visit_partners",
    "visit_held",
]

SEPARATE_VISITS = "separate_visit"
READY = "ready"
READ_STATUSES = (READY, "approved", "exported", AUDITED)
LOCK_NAME = "visit:{practice}:{provider}:{day}"
READ_PATIENT = Analysis.report["patient"]["name"].astext


@dataclass(frozen=True, slots=True)
class Visit:
    provider_id: str | None
    service_date: date | None
    patient_name: str | None
    birth_date: date | None = None
    project_id: str | None = None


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
    read_name: str | None = None
    lane_reason: str | None = None
    project_id: str | None = None

    def sees(self, visit: Visit) -> bool:
        if self.project_id != visit.project_id:
            return False
        return same_patient(self.patient_name, self.birth_date, visit.patient_name, visit.birth_date)

    def same_visit_as(self, other: SameVisit) -> bool:
        if self.id == other.id or not self.read_name or not other.read_name or self.project_id != other.project_id:
            return False
        if (self.provider_id, self.service_date) != (other.provider_id, other.service_date):
            return False
        named = same_patient(self.patient_name, self.birth_date, other.patient_name, other.birth_date)
        return named and same_patient(self.read_name, self.birth_date, other.read_name, other.birth_date)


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
        Note.service_date == visit.service_date,
        Note.provider_id == visit.provider_id,
    )
    return any(row.sees(visit) for row in rows)


async def open_same_visits(db: AsyncSession, note: Note) -> list[SameVisit]:
    return (await open_same_visits_of(db, [note])).get(note.id, [])


async def held_note_ids(db: AsyncSession, notes: Sequence[Note]) -> set[str]:
    return set(await open_same_visits_of(db, notes))


async def open_same_visits_of(db: AsyncSession, notes: Sequence[Note]) -> dict[str, list[SameVisit]]:
    rows = await _read_rows(db, [note for note in notes if note.status in READ_STATUSES and note.current_analysis_id])
    found = {note.id: same for note in notes if (same := _same_as(note.id, rows))}
    if not found:
        return {}
    separated = await _separated(db, sorted(found))
    kept = {note_id: [row for row in same if row.id not in separated[note_id]] for note_id, same in found.items()}
    return {note_id: same for note_id, same in kept.items() if same}


async def same_visit_partners(db: AsyncSession, note: Note) -> list[Note]:
    rows = await _read_rows(db, [note])
    me = next((row for row in rows if row.id == note.id), None)
    ids = [
        row.id
        for row in rows
        if row.id != note.id
        and row.status == READY
        and (row.lane_reason == SAME_VISIT_LANE_REASON or (me is not None and row.same_visit_as(me)))
    ]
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


def _same_as(note_id: str, rows: list[SameVisit]) -> list[SameVisit]:
    me = next((row for row in rows if row.id == note_id), None)
    return [] if me is None else [row for row in rows if row.same_visit_as(me)]


async def _read_rows(db: AsyncSession, notes: Sequence[Note]) -> list[SameVisit]:
    if not notes:
        return []
    return await _live_notes(
        db,
        Note.practice_id.in_(sorted({note.practice_id for note in notes})),
        Note.service_date.in_(sorted({note.service_date for note in notes})),
        Note.provider_id.in_(sorted({note.provider_id for note in notes})),
        Note.current_analysis_id.is_not(None),
        Note.status.in_(READ_STATUSES),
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
            READ_PATIENT,
            Note.lane_reason,
            Note.project_id,
        )
        .outerjoin(Analysis, Analysis.id == Note.current_analysis_id)
        .where(*conditions, Note.status != VOIDED, Note.patient_name.is_not(None))
        .order_by(Note.created_at, Note.id)
    )
    return [SameVisit(*row) for row in rows.tuples()]


async def _separated(db: AsyncSession, note_ids: list[str]) -> dict[str, set[str]]:
    rows = await db.execute(
        select(NoteChange.note_id, NoteChange.new_value).where(
            NoteChange.note_id.in_(note_ids), NoteChange.field == SEPARATE_VISITS
        )
    )
    found: dict[str, set[str]] = {note_id: set() for note_id in note_ids}
    for note_id, other in rows.tuples():
        if other:
            found[note_id].add(other)
    return found
