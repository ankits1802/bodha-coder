from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Note, Practice
from app.services.finding import Encounter

__all__ = [
    "CONVENTIONS",
    "MULTIPLE_MORBIDITIES",
    "counts_multiple_morbidities",
    "encounter_for",
    "encounter_of",
    "set_multiple_morbidities",
]

CONVENTIONS = "coding_conventions"
MULTIPLE_MORBIDITIES = "multiple_morbidities"


def counts_multiple_morbidities(practice: Practice) -> bool:
    stored = (practice.setup or {}).get(CONVENTIONS) or {}
    value = stored.get(MULTIPLE_MORBIDITIES)
    return True if value is None else bool(value)


def set_multiple_morbidities(practice: Practice, counted: bool) -> None:
    setup = practice.setup or {}
    practice.setup = {**setup, CONVENTIONS: {**(setup.get(CONVENTIONS) or {}), MULTIPLE_MORBIDITIES: counted}}


def encounter_for(note: Note, practice: Practice) -> Encounter:
    return Encounter(note.place_code, note.service_date, counts_multiple_morbidities(practice))


async def encounter_of(db: AsyncSession, note: Note) -> Encounter:
    return encounter_for(note, await db.get_one(Practice, note.practice_id))
