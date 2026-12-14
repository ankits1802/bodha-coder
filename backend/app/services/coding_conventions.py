from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.contracts import VisitTypeSource
from app.codes.credentials import is_physician
from app.models import Note, Practice, Provider
from app.services.finding import Encounter
from app.services.payers import review_payer
from app.services.visit_types import visit_type_source

__all__ = [
    "CONVENTIONS",
    "PRACTICE_CODERS",
    "counts_practice_coders",
    "encounter_for",
    "encounter_of",
    "set_practice_coders",
]

CONVENTIONS = "coding_conventions"
PRACTICE_CODERS = "practice_coders"
EARLIER_KEY = "multiple_morbidities"


def counts_practice_coders(practice: Practice) -> bool:
    stored = (practice.setup or {}).get(CONVENTIONS) or {}
    value = stored.get(PRACTICE_CODERS, stored.get(EARLIER_KEY))
    return True if value is None else bool(value)


def set_practice_coders(practice: Practice, counted: bool) -> None:
    setup = practice.setup or {}
    kept = {key: value for key, value in (setup.get(CONVENTIONS) or {}).items() if key != EARLIER_KEY}
    practice.setup = {**setup, CONVENTIONS: {**kept, PRACTICE_CODERS: counted}}


def encounter_for(
    note: Note, practice: Practice, provider: Provider, *, visit_type_source: VisitTypeSource | None
) -> Encounter:
    payer = review_payer(practice, note.payer)
    return Encounter(
        note.place_code,
        note.service_date,
        counts_practice_coders(practice),
        payer.plan if payer else None,
        is_physician(provider.credential),
        provider.name,
        note.visit_type,
        visit_type_source,
    )


async def encounter_of(db: AsyncSession, note: Note) -> Encounter:
    practice = await db.get_one(Practice, note.practice_id)
    provider = await db.get_one(Provider, note.provider_id)
    return encounter_for(note, practice, provider, visit_type_source=await visit_type_source(db, note.id))
