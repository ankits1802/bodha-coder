from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.messenger import Messenger
from app.adapters.object_store import ObjectStore
from app.adapters.seal_keys import RecordSigner
from app.api.bodies import SignatureDraftBody
from app.api.request_bodies import DraftBody, LevelChangeBody, ProviderSigningBody, SignBody
from app.core.config import get_settings
from app.core.deps import ProviderActor
from app.models import AddendumRequest, Practice, Provider
from app.services import (
    level_changes,
    page_words,
    provider_missing,
    provider_session,
    provider_signing,
    request_updates,
    signatures,
)
from app.services.addenda import shown_questions
from app.services.addendum_text import Answer
from app.services.attestations import attestation_for
from app.services.note_files import ServedDocument, served_pdf

__all__ = [
    "answer_level",
    "document_file",
    "document_url",
    "document_words",
    "draft_signature",
    "moment",
    "owner_names",
    "requests_view",
    "save_draft",
    "sign_requests",
]


def moment(at: datetime | None) -> str | None:
    return at.isoformat() if at else None


async def requests_view(
    db: AsyncSession, store: ObjectStore, actor: ProviderActor, *, note_id: str | None = None
) -> dict[str, Any]:
    provider, practice, cards = await provider_session.provider_requests(db, actor, note_id=note_id)
    remembered = await signatures.adopted_signature(db, _owner(actor))
    return {
        "practice_name": practice.name,
        "provider_name": provider_session.signer_label(provider),
        "signature": await signatures.signature_card(store, remembered) if remembered else None,
        "requests": [await _card_view(db, card) for card in cards],
    }


async def document_url(db: AsyncSession, store: ObjectStore, actor: ProviderActor, request_id: str) -> str:
    key = await provider_session.provider_document_key(db, actor, request_id)
    return await store.signed_url(key, seconds=get_settings().pdf_link_seconds)


async def document_file(db: AsyncSession, store: ObjectStore, actor: ProviderActor, note_id: str) -> ServedDocument:
    return await served_pdf(store, await provider_session.provider_pdf_note(db, actor, note_id))


async def document_words(db: AsyncSession, store: ObjectStore, actor: ProviderActor, note_id: str) -> dict[str, Any]:
    note = await provider_session.provider_shown_note(db, actor, note_id)
    words = await page_words.document_words(db, store, note)
    if page_words.shows_words(words):
        await provider_session.record_scan_text(db, actor, note)
    return words


async def save_draft(db: AsyncSession, actor: ProviderActor, request_id: str, body: DraftBody) -> str | None:
    answers = [Answer(item.key, item.choice, item.comment) for item in body.answers]
    return await provider_session.save_draft(db, actor, request_id, answers, body.wording)


async def draft_signature(
    db: AsyncSession, tools: signatures.SignatureTools, actor: ProviderActor, body: SignatureDraftBody
) -> dict[str, Any]:
    draft = signatures.SignatureDraft(body.source, body.typed_name, body.image, actor.ip, actor.user_agent)
    row = await signatures.capture(db, tools, _owner(actor), draft)
    return await signatures.signature_card(tools.store, row)


async def sign_requests(
    db: AsyncSession, mail: Messenger, signer: RecordSigner, actor: ProviderActor, body: SignBody
) -> dict[str, Any]:
    items = [
        provider_signing.SignedItem(
            item.request_id, [Answer(a.key, a.choice, a.comment) for a in item.answers], item.wording
        )
        for item in body.items
    ]
    reply = provider_signing.SignedSet(items, body.confirmed, body.attestation, _choice(body))
    outcome = await provider_signing.sign_set(db, signer, actor, reply)
    await request_updates.tell_senders(db, mail, outcome.signed, request_updates.ANSWERED_UPDATE)
    return {"signed": [{"request_id": item.id, "addendum_text": item.addendum_text or ""} for item in outcome.requests]}


async def answer_level(
    db: AsyncSession, mail: Messenger, signer: RecordSigner, actor: ProviderActor, body: LevelChangeBody
) -> dict[str, str]:
    reply = level_changes.LevelAnswer(
        body.request_id, body.answer, body.comment, body.confirmed, body.attestation, _choice(body)
    )
    request = await level_changes.answer_level_change(db, mail, signer, actor, reply)
    return {"status": request.status, "answer": body.answer}


def owner_names(provider: Provider, practice: Practice) -> dict[str, str]:
    return {"practice_name": practice.name, "provider_name": provider_session.signer_label(provider)}


def _owner(actor: ProviderActor) -> signatures.SignatureOwner:
    return signatures.SignatureOwner.provider(actor.provider_id, actor.practice_id)


def _choice(body: ProviderSigningBody) -> signatures.SignatureChoice:
    return signatures.SignatureChoice(body.signature_id, body.remember_signature)


async def _card_view(db: AsyncSession, card: provider_session.RequestCard) -> dict[str, Any]:
    request, note = card.request, card.note
    return {
        "id": request.id,
        "status": request.status,
        "purpose": request.purpose,
        "patient": {"name": note.patient_name, "age": note.patient_age, "sex": note.patient_sex},
        "service_date": note.service_date.isoformat(),
        "visit_type": note.visit_type,
        "place_code": note.place_code,
        "place_name": card.place_name,
        "requested_by": card.requested_by,
        "requested_at": request.created_at.isoformat(),
        "answered_at": moment(request.answered_at),
        "expires_at": request.expires_at.isoformat(),
        "questions": shown_questions(provider_missing.ordered_questions(request.questions)),
        "texts": [{"revision": t.revision, "source": t.source, "text": t.text} for t in card.texts],
        "addendum_text": request.addendum_text,
        "attestation": attestation_for(request.purpose),
        "level_change": await level_changes.level_view(db, request),
        "level_rows": card.levels,
        "missing": await _missing(db, request),
        "fixes": [asdict(line) for line in await provider_missing.fix_lines(db, request)],
        "draft": {"answers": card.draft.answers, "wording": card.draft.wording} if card.draft else None,
        "preview": card.preview,
    }


async def _missing(db: AsyncSession, request: AddendumRequest) -> list[dict[str, Any]]:
    items = await provider_missing.missing_items(db, request)
    return [asdict(kind) for kind in provider_missing.by_kind(items)]
