from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Actor
from app.core.errors import AppError, Conflict, Forbidden, Invalid, NotFound
from app.core.roles import ADMINS
from app.models import VOIDED, AddendumRequest, Analysis, Note, utcnow
from app.services.analysis import request_analysis
from app.services.audit_log import record_access
from app.services.claim_status import claim_states, is_open
from app.services.held_files import unless_held
from app.services.note_change_history import record_note_change
from app.services.placement import locked_visit_partners, refresh_placement, refresh_placements
from app.services.review_actions import cancel_level_confirmations
from app.services.round_members import leave_if_moved
from app.services.same_visits import open_same_visits
from app.services.source_links import return_to_split, take_back_from_split

__all__ = [
    "ALREADY_VOIDED",
    "BEING_READ",
    "CLAIM_SENT",
    "OPEN_REQUEST",
    "READ_BY_BODHA",
    "REASON_LENGTH",
    "TAKEN_FILE",
    "VOIDABLE_UNREAD",
    "VOIDED_NOTE",
    "given_reason",
    "refuse_voided",
    "restore_note",
    "void_locked_notes",
    "void_notes",
    "void_refusals",
]

REASON_LENGTH = 2000
VOIDABLE_UNREAD = ("queued", "failed")
READING = "reading"
READY = "ready"
APPROVED = "approved"
ALREADY_VOIDED, BEING_READ, READ_BY_BODHA, OPEN_REQUEST = "voided", "reading", "read", "provider_request"
CLAIM_SENT = "claim_sent"
VOIDED_NOTE = "this note is voided; an admin can restore it"
TAKEN_FILE = "another note now holds this PDF"
VOIDED_ACTION, RESTORED_ACTION = "voided note", "restored note"
IN_FLIGHT_REFUSED = "a note being read or already voided cannot be voided"
REFUSAL_ERRORS: dict[str, tuple[type[AppError], str]] = {
    ALREADY_VOIDED: (Conflict, IN_FLIGHT_REFUSED),
    BEING_READ: (Conflict, IN_FLIGHT_REFUSED),
    READ_BY_BODHA: (Forbidden, "only an admin can void a note Bodha has read"),
    OPEN_REQUEST: (Conflict, "cancel the open provider request before voiding"),
    CLAIM_SENT: (Conflict, "this visit's claim is with the clearinghouse; void it if the claim comes back rejected"),
}


def refuse_voided(note: Note) -> None:
    if note.status == VOIDED:
        raise Conflict(VOIDED_NOTE)


async def void_notes(db: AsyncSession, actor: Actor, note_ids: list[str], reason: str) -> list[str]:
    why = given_reason(reason)
    notes = await _locked_notes(db, actor, note_ids)
    refusals = await void_refusals(db, actor, notes)
    for note in notes:
        _raise_refusal(refusals.get(note.id))
    await void_locked_notes(db, actor, notes, why)
    await db.commit()
    return [note.id for note in notes]


async def void_refusals(db: AsyncSession, actor: Actor, notes: Sequence[Note]) -> dict[str, str]:
    note_ids = [note.id for note in notes]
    blocked = {**await _claims_sent(db, note_ids), **dict.fromkeys(await _asked_notes(db, note_ids), OPEN_REQUEST)}
    found = {note.id: _refusal(actor, note, blocked) for note in notes}
    return {note_id: refusal for note_id, refusal in found.items() if refusal is not None}


async def void_locked_notes(db: AsyncSession, actor: Actor, notes: Sequence[Note], why: str) -> None:
    partners = await locked_visit_partners(db, notes)
    for note in notes:
        await _void(db, actor, note, why)
    await return_to_split(db, notes)
    await refresh_placements(db, partners)


async def restore_note(db: AsyncSession, actor: Actor, note_id: str, reason: str) -> Note:
    why = given_reason(reason)
    note = (await _locked_notes(db, actor, [note_id]))[0]
    if note.status != VOIDED:
        raise Conflict("only a voided note can be restored")
    await take_back_from_split(db, note)
    restored = note.status_before_void or "failed"

    async def unvoid() -> None:
        note.status, note.status_before_void = restored, None
        note.voided_at, note.voided_by, note.void_reason = None, None, None

    if not await unless_held(db, unvoid):
        raise Conflict(TAKEN_FILE)
    if restored == "queued":
        await request_analysis(db, note, reason="restored")
    await _place_restored(db, note)
    record_note_change(db, actor, note, "status", old=VOIDED, new=note.status, reason=why)
    record_access(db, actor, RESTORED_ACTION, note_id=note.id, detail=f"back to {note.status}")
    await db.commit()
    return note


def given_reason(reason: str) -> str:
    why = reason.strip()
    if not why:
        raise Invalid("give the reason")
    if len(why) > REASON_LENGTH:
        raise Invalid(f"keep the reason under {REASON_LENGTH} characters")
    return why


async def _locked_notes(db: AsyncSession, actor: Actor, note_ids: list[str]) -> list[Note]:
    wanted = set(note_ids)
    query = select(Note).where(Note.practice_id == actor.practice_id, Note.id.in_(wanted)).with_for_update()
    notes = list((await db.scalars(query.order_by(Note.id))).all())
    if not wanted or len(notes) != len(wanted):
        raise NotFound("note not found")
    return notes


def _refusal(actor: Actor, note: Note, blocked: dict[str, str]) -> str | None:
    if note.status == VOIDED:
        return ALREADY_VOIDED
    if note.status == READING:
        return BEING_READ
    unread = note.status in VOIDABLE_UNREAD and note.current_analysis_id is None
    if actor.role not in ADMINS and not unread:
        return READ_BY_BODHA
    return blocked.get(note.id)


def _raise_refusal(refusal: str | None) -> None:
    if refusal is None:
        return
    error, message = REFUSAL_ERRORS[refusal]
    raise error(message)


async def _asked_notes(db: AsyncSession, note_ids: list[str]) -> set[str]:
    if not note_ids:
        return set()
    rows = await db.scalars(
        select(AddendumRequest.note_id).where(AddendumRequest.note_id.in_(note_ids), AddendumRequest.status == "sent")
    )
    return set(rows.all())


async def _claims_sent(db: AsyncSession, note_ids: list[str]) -> dict[str, str]:
    states = await claim_states(db, note_ids, utcnow())
    return {note_id: CLAIM_SENT for note_id, state in states.items() if not is_open(state)}


async def _void(db: AsyncSession, actor: Actor, note: Note, why: str) -> None:
    previous = note.status
    await db.execute(
        update(Analysis).where(Analysis.note_id == note.id, Analysis.status == "queued").values(status="superseded")
    )
    note.status, note.status_before_void = VOIDED, previous
    note.voided_at, note.voided_by, note.void_reason = utcnow(), actor.user.id, why
    record_note_change(db, actor, note, "status", old=previous, new=VOIDED, reason=why)
    record_access(db, actor, VOIDED_ACTION, note_id=note.id, detail=f"was {previous}")
    await leave_if_moved(db, note, None)


async def _place_restored(db: AsyncSession, note: Note) -> None:
    partners = await locked_visit_partners(db, [note])
    held = await open_same_visits(db, note)
    if note.status == APPROVED and held:
        note.status, note.approved_by, note.approved_at = READY, None, None
        await cancel_level_confirmations(db, note.id)
    if note.status == READY and (note.lane is None or held):
        await refresh_placement(db, note)
    await refresh_placements(db, partners)
