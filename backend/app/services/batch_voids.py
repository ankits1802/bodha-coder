from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Actor
from app.core.errors import Forbidden, Invalid, NotFound
from app.core.roles import ADMINS
from app.models import VOIDED, Batch, Note
from app.models.upload_runs import UploadRun
from app.services.audit_log import record_activity
from app.services.note_voids import (
    ALREADY_VOIDED,
    BEING_READ,
    CLAIM_SENT,
    OPEN_REQUEST,
    void_locked_notes,
    void_refusals,
)
from app.services.upload_runs import run_of_batch

__all__ = [
    "ALREADY_EXPORTED",
    "BATCH_REFUSALS",
    "BATCH_VOIDED",
    "BATCH_VOID_REASONS",
    "RUN_KEY",
    "UPLOAD_KEY",
    "BatchKey",
    "BatchVoid",
    "RefusedNote",
    "VoidPreview",
    "void_batch",
    "void_preview",
]

BATCH_VOID_REASONS = {
    "uploaded_by_mistake": "Uploaded by mistake",
    "wrong_provider_or_date": "Wrong provider or date",
    "uploaded_twice": "Uploaded twice",
}
EXPORTED = "exported"
APPROVED = "approved"
ALREADY_EXPORTED = "exported"
BATCH_REFUSALS = (BEING_READ, OPEN_REQUEST, ALREADY_EXPORTED)
BATCH_VOIDED = "batch voided"
RUN_KEY, UPLOAD_KEY = "run", "upload"
ADMINS_ONLY = "only an admin can void a batch"


@dataclass(frozen=True)
class BatchKey:
    kind: Literal["run", "upload"]
    id: str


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


@dataclass(frozen=True)
class VoidPreview:
    voidable: int
    approved: int
    kept: dict[str, int]


async def void_batch(db: AsyncSession, actor: Actor, key: BatchKey, reason: str) -> BatchVoid:
    if actor.role not in ADMINS:
        raise Forbidden(ADMINS_ONLY)
    why = BATCH_VOID_REASONS.get(reason)
    if why is None:
        raise Invalid(f"{reason} is not a reason to void a batch")
    batch_ids = await _batch_ids(db, actor, key)
    notes = await _locked_batch_notes(db, actor.practice_id, batch_ids)
    refusals = await _batch_refusals(db, actor, notes)
    voidable = [note for note in notes if note.id not in refusals]
    await void_locked_notes(db, actor, voidable, why)
    settled = [note_id for note_id, refusal in refusals.items() if refusal == ALREADY_VOIDED]
    refused = [RefusedNote(note_id, refusal) for note_id, refusal in refusals.items() if refusal != ALREADY_VOIDED]
    if voidable:
        detail = f"batch {key.id}: {len(voidable)} voided, {len(refused)} refused ({why})"
        record_activity(db, actor, BATCH_VOIDED, practice_id=actor.practice_id, detail=detail)
    await db.commit()
    return BatchVoid(key.id, [note.id for note in voidable], settled, refused)


async def void_preview(db: AsyncSession, actor: Actor, key: BatchKey) -> VoidPreview:
    if actor.role not in ADMINS:
        raise Forbidden(ADMINS_ONLY)
    batch_ids = await _batch_ids(db, actor, key)
    query = select(Note).where(
        Note.practice_id == actor.practice_id, Note.batch_id.in_(batch_ids), Note.status != VOIDED
    )
    notes = list((await db.scalars(query)).all())
    refusals = await _batch_refusals(db, actor, notes)
    voidable = [note for note in notes if note.id not in refusals]
    approved = sum(note.status == APPROVED for note in voidable)
    return VoidPreview(len(voidable), approved, dict(Counter(refusals.values())))


async def _batch_ids(db: AsyncSession, actor: Actor, key: BatchKey) -> list[str]:
    batch_ids = list((await db.scalars(_batch_rows(actor, key))).all())
    if not batch_ids:
        raise NotFound("batch not found")
    return batch_ids


def _batch_rows(actor: Actor, key: BatchKey) -> Select[Any]:
    if key.kind == RUN_KEY:
        return (
            select(Batch.id)
            .join(UploadRun, run_of_batch())
            .where(UploadRun.id == key.id, UploadRun.practice_id == actor.practice_id)
        )
    return select(Batch.id).where(Batch.id == key.id, Batch.practice_id == actor.practice_id)


async def _batch_refusals(db: AsyncSession, actor: Actor, notes: list[Note]) -> dict[str, str]:
    exported = {note.id: ALREADY_EXPORTED for note in notes if note.status == EXPORTED}
    refusals = await void_refusals(db, actor, notes)
    sent = {note_id: ALREADY_EXPORTED for note_id, refusal in refusals.items() if refusal == CLAIM_SENT}
    return {**refusals, **sent, **exported}


async def _locked_batch_notes(db: AsyncSession, practice_id: str, batch_ids: list[str]) -> list[Note]:
    query = select(Note).where(Note.practice_id == practice_id, Note.batch_id.in_(batch_ids))
    return list((await db.scalars(query.order_by(Note.id).with_for_update())).all())
