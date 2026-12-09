from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Actor
from app.core.errors import Forbidden, Invalid, NotFound
from app.core.roles import ADMINS
from app.models import Batch, Note
from app.services.audit_log import record_activity
from app.services.note_voids import ALREADY_VOIDED, BEING_READ, OPEN_REQUEST, void_locked_notes, void_refusals

__all__ = [
    "ALREADY_EXPORTED",
    "BATCH_REFUSALS",
    "BATCH_VOIDED",
    "BATCH_VOID_REASONS",
    "BatchVoid",
    "RefusedNote",
    "void_batch",
]

BATCH_VOID_REASONS = {
    "uploaded_by_mistake": "Uploaded by mistake",
    "wrong_provider_or_date": "Wrong provider or date",
    "uploaded_twice": "Uploaded twice",
}
EXPORTED = "exported"
ALREADY_EXPORTED = "exported"
BATCH_REFUSALS = (BEING_READ, OPEN_REQUEST, ALREADY_EXPORTED)
BATCH_VOIDED = "batch voided"


@dataclass(frozen=True)
class RefusedNote:
    note_id: str
    reason: str


@dataclass(frozen=True)
class BatchVoid:
    batch_id: str
    voided: list[str]
    already_voided: list[str]
    refused: list[RefusedNote]


async def void_batch(db: AsyncSession, actor: Actor, batch_id: str, reason: str) -> BatchVoid:
    if actor.role not in ADMINS:
        raise Forbidden("only an admin can void a batch")
    why = BATCH_VOID_REASONS.get(reason)
    if why is None:
        raise Invalid(f"{reason} is not a reason to void a batch")
    batch = await _batch(db, actor, batch_id)
    notes = await _locked_batch_notes(db, batch)
    refusals = await _batch_refusals(db, actor, notes)
    voidable = [note for note in notes if note.id not in refusals]
    await void_locked_notes(db, actor, voidable, why)
    settled = [note_id for note_id, refusal in refusals.items() if refusal == ALREADY_VOIDED]
    refused = [RefusedNote(note_id, refusal) for note_id, refusal in refusals.items() if refusal != ALREADY_VOIDED]
    if voidable:
        detail = f"batch {batch.id}: {len(voidable)} voided, {len(refused)} refused ({why})"
        record_activity(db, actor, BATCH_VOIDED, practice_id=batch.practice_id, detail=detail)
    await db.commit()
    return BatchVoid(batch.id, [note.id for note in voidable], settled, refused)


async def _batch(db: AsyncSession, actor: Actor, batch_id: str) -> Batch:
    batch = await db.scalar(select(Batch).where(Batch.id == batch_id, Batch.practice_id == actor.practice_id))
    if batch is None:
        raise NotFound("batch not found")
    return batch


async def _batch_refusals(db: AsyncSession, actor: Actor, notes: list[Note]) -> dict[str, str]:
    exported = {note.id: ALREADY_EXPORTED for note in notes if note.status == EXPORTED}
    return {**await void_refusals(db, actor, notes), **exported}


async def _locked_batch_notes(db: AsyncSession, batch: Batch) -> list[Note]:
    query = select(Note).where(Note.practice_id == batch.practice_id, Note.batch_id == batch.id)
    return list((await db.scalars(query.order_by(Note.id).with_for_update())).all())
