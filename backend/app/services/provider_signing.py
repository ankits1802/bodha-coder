from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.seal_keys import RecordSigner
from app.core.deps import ProviderActor
from app.core.errors import Conflict, Invalid
from app.models import QUESTIONS_PURPOSE, AddendumDraft, AddendumRequest, Note, NoteText, Practice, Provider, utcnow
from app.services.addendum_text import MAX_WORDING, Answer, addendum_body, late_entry_header, signed_text
from app.services.analysis import next_revision, request_analysis
from app.services.answer_options import answer_options
from app.services.attestations import (
    ADDENDUM_ATTESTATION,
    ALREADY_ANSWERED,
    Statement,
    checked_wording,
    record_attestation,
)
from app.services.audit_log import record_provider_access
from app.services.inbox import Notice, notify
from app.services.placement import refresh_placement
from app.services.provider_links import is_open
from app.services.provider_missing import ordered_questions
from app.services.provider_session import session_request, signer_label, signing_day
from app.services.query_options import OTHER_ANSWER
from app.services.request_askers import asker_of
from app.services.sealing import SignedBy, provider_signer, seal_attestation
from app.services.signatures import SignatureChoice, provider_signature

__all__ = ["ANSWERED", "WORDING_EDITED", "SignOutcome", "SignedItem", "SignedSet", "sign_set"]

ANSWERED = "provider_answered"
ANSWERED_STATUS = "answered"
SIGNED = "signed addendum"
WORDING_EDITED = "edited addendum wording"


@dataclass(frozen=True)
class SignedItem:
    request_id: str
    answers: list[Answer]
    wording: str | None


@dataclass(frozen=True)
class SignedSet:
    items: list[SignedItem]
    confirmed: bool
    attestation: str | None
    signature: SignatureChoice


@dataclass(frozen=True)
class SignOutcome:
    signed: list[AddendumRequest]
    already: list[AddendumRequest]

    @property
    def requests(self) -> list[AddendumRequest]:
        return [*self.signed, *self.already]


@dataclass
class Signing:
    signer: RecordSigner
    actor: ProviderActor
    provider: Provider
    practice: Practice
    signed_by: SignedBy
    wording: str
    queued: set[str] = field(default_factory=set)


async def sign_set(db: AsyncSession, signer: RecordSigner, actor: ProviderActor, reply: SignedSet) -> SignOutcome:
    if not reply.items:
        raise Invalid("choose at least one request to sign")
    if not reply.confirmed:
        raise Invalid("confirm the answers are clinically accurate")
    if len({item.request_id for item in reply.items}) < len(reply.items):
        raise Invalid("each request is signed once")
    wording = checked_wording(ADDENDUM_ATTESTATION, reply.attestation)
    pairs = [(await _signable(db, actor, item.request_id), item) for item in reply.items]
    pending = [(request, item) for request, item in pairs if request.status != ANSWERED_STATUS]
    already = [request for request, _ in pairs if request.status == ANSWERED_STATUS]
    if pending:
        provider = await db.get_one(Provider, actor.provider_id)
        practice = await db.get_one(Practice, actor.practice_id)
        signature = await provider_signature(db, actor, reply.signature)
        signing = Signing(signer, actor, provider, practice, provider_signer(actor, provider, signature), wording)
        for request, item in pending:
            await _sign_one(db, signing, request, item)
    await db.commit()
    return SignOutcome([request for request, _ in pending], already)


async def _signable(db: AsyncSession, actor: ProviderActor, request_id: str) -> AddendumRequest:
    earlier = await db.get(AddendumRequest, request_id)
    if earlier is not None and _signed_by(earlier, actor):
        return earlier
    found = await session_request(db, actor, request_id)
    request = await db.get_one(AddendumRequest, found.id, with_for_update=True, populate_existing=True)
    if request.purpose != QUESTIONS_PURPOSE:
        raise Conflict("answer the visit level question with its own choices instead")
    if _signed_by(request, actor):
        return request
    if not is_open(request, utcnow()):
        raise Conflict(ALREADY_ANSWERED)
    return request


def _signed_by(request: AddendumRequest, actor: ProviderActor) -> bool:
    mine = request.provider_id == actor.provider_id and request.practice_id == actor.practice_id
    return mine and request.purpose == QUESTIONS_PURPOSE and request.status == ANSWERED_STATUS


async def _sign_one(db: AsyncSession, signing: Signing, request: AddendumRequest, item: SignedItem) -> None:
    note = await db.get_one(Note, request.note_id, with_for_update={"key_share": True}, populate_existing=True)
    chosen = _validated(request.questions, item.answers)
    signed_on = signing_day(signing.practice, utcnow())
    header = late_entry_header(signer_label(signing.provider), signed_on=signed_on, visit_on=note.service_date)
    body = addendum_body(ordered_questions(request.questions), chosen)
    edited = _edited(item.wording)
    added = (edited or body).strip()
    text = signed_text(header, added)
    request.answers = [{"key": answer.key, "choice": answer.choice, "comment": answer.comment} for answer in chosen]
    request.addendum_text, request.built_text = (text if added else None), signed_text(header, body)
    request.status, request.answered_at = "answered", utcnow()
    statement = await record_attestation(db, signing.actor, request, Statement(signing.wording, text, "signed", None))
    await seal_attestation(db, signing.signer, signing.signed_by, statement, note)
    if added:
        await _add_to_note(db, signing, note, request, text)
    else:
        await refresh_placement(db, note)
    _record_signed(db, signing, note, edited is not None and edited != body.strip())
    notice = Notice(ANSWERED, signing.provider.name, note_id=note.id, payload={"questions": len(chosen)})
    asker = await asker_of(db, request)
    await notify(db, note.practice_id, [asker] if asker else [], notice)
    await db.execute(delete(AddendumDraft).where(AddendumDraft.request_id == request.id))


async def _add_to_note(db: AsyncSession, signing: Signing, note: Note, request: AddendumRequest, text: str) -> None:
    revision = await next_revision(db, NoteText, note.id)
    db.add(NoteText(note_id=note.id, revision=revision, source="addendum", text=text, addendum_request_id=request.id))
    await db.flush()
    await _read_again(db, signing, note)


async def _read_again(db: AsyncSession, signing: Signing, note: Note) -> None:
    if note.id in signing.queued:
        return
    note.status = "queued"
    await request_analysis(db, note, reason="addendum")
    signing.queued.add(note.id)


def _record_signed(db: AsyncSession, signing: Signing, note: Note, edited: bool) -> None:
    name = signing.provider.name
    record_provider_access(db, signing.actor, name, SIGNED, note_id=note.id)
    if edited:
        record_provider_access(db, signing.actor, name, WORDING_EDITED, note_id=note.id)


def _edited(wording: str | None) -> str | None:
    words = (wording or "").strip()
    if not words:
        return None
    if len(words) > MAX_WORDING:
        raise Invalid(f"keep the addendum to {MAX_WORDING} characters")
    return words


def _validated(questions: Sequence[dict[str, Any]], answers: Sequence[Answer]) -> list[Answer]:
    by_key = {item.key: item for item in answers}
    chosen: list[Answer] = []
    for question in questions:
        found = by_key.get(question["key"])
        if found is None or found.choice not in answer_options(question):
            raise Invalid("answer every question with one of its choices")
        comment = (found.comment or "").strip() or None
        if found.choice == OTHER_ANSWER and comment is None:
            raise Invalid("write your answer when choosing Other")
        chosen.append(Answer(found.key, found.choice, comment))
    return chosen
