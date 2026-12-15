from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.calendar import zone_named
from app.core.deps import PROVIDER_SESSION_LIMIT, ProviderActor
from app.core.errors import Conflict, Invalid, NotFound
from app.models import (
    LEVEL_CHANGE_PURPOSE,
    QUESTIONS_PURPOSE,
    AddendumDraft,
    AddendumRequest,
    Note,
    NoteText,
    PlaceOfService,
    Practice,
    Provider,
    User,
    utcnow,
)
from app.services.addendum_text import MAX_WORDING, Answer, addendum_body, late_entry_header, signed_text
from app.services.answer_options import answer_options
from app.services.audit_guard import requests_outside_audits
from app.services.audit_log import record_provider_access
from app.services.note_texts import current_texts, note_texts
from app.services.page_words import SCAN_TEXT_ACTION
from app.services.provider_levels import level_rows
from app.services.provider_links import is_open, link_requests, open_requests, waiting_requests
from app.services.provider_missing import ordered_questions
from app.services.request_askers import BODHA_SENDER

__all__ = [
    "DRAFT_SAVED",
    "RequestCard",
    "answers_of",
    "drop_closed_drafts",
    "provider_document_key",
    "provider_pdf_note",
    "provider_requests",
    "provider_shown_note",
    "record_scan_text",
    "save_draft",
    "session_request",
    "session_requests",
    "signer_label",
    "signing_day",
]

DRAFT_SAVED = "saved draft answers"
NOT_OPEN = "this request is closed"
OPENED_PDF = "opened PDF"
NO_NOTE = "note not found"
OPEN_STATUS = "sent"


@dataclass(frozen=True)
class RequestCard:
    request: AddendumRequest
    note: Note
    texts: list[NoteText]
    place_name: str | None
    requested_by: str | None
    draft: AddendumDraft | None
    preview: str | None
    levels: list[dict[str, Any]] | None = None


async def session_requests(db: AsyncSession, actor: ProviderActor) -> list[AddendumRequest]:
    now = utcnow()
    opened = await open_requests(db, actor.provider_id, actor.practice_id, now)
    merged = {item.id: item for item in [*opened, *await _signed_requests(db, actor)]}
    return sorted(merged.values(), key=lambda item: item.created_at)


async def session_request(db: AsyncSession, actor: ProviderActor, request_id: str) -> AddendumRequest:
    found = next((item for item in await session_requests(db, actor) if item.id == request_id), None)
    if found is None:
        raise NotFound("request not found")
    return found


async def provider_requests(
    db: AsyncSession, actor: ProviderActor, *, note_id: str | None = None
) -> tuple[Provider, Practice, list[RequestCard]]:
    provider = await db.get_one(Provider, actor.provider_id)
    practice = await db.get_one(Practice, actor.practice_id)
    requests = [item for item in await session_requests(db, actor) if note_id in (None, item.note_id)]
    if note_id is not None and not requests:
        raise NotFound(NO_NOTE)
    cards = [await _card(db, actor, (provider, practice), request) for request in requests]
    for card in cards:
        record_provider_access(db, actor, provider.name, "opened addendum request", note_id=card.note.id)
    if actor.signed_in:
        _mark_seen([card.request for card in cards], utcnow())
    await db.commit()
    return provider, practice, cards


async def provider_document_key(db: AsyncSession, actor: ProviderActor, request_id: str) -> str:
    request = await session_request(db, actor, request_id)
    return (await _opened_pdf(db, actor, request.note_id)).file_key


async def provider_pdf_note(db: AsyncSession, actor: ProviderActor, note_id: str) -> Note:
    note = await provider_shown_note(db, actor, note_id)
    return await _opened_pdf(db, actor, note.id)


async def provider_shown_note(db: AsyncSession, actor: ProviderActor, note_id: str) -> Note:
    if not any(item.note_id == note_id for item in await session_requests(db, actor)):
        raise NotFound(NO_NOTE)
    return await db.get_one(Note, note_id)


async def record_scan_text(db: AsyncSession, actor: ProviderActor, note: Note) -> None:
    provider = await db.get_one(Provider, actor.provider_id)
    record_provider_access(db, actor, provider.name, SCAN_TEXT_ACTION, note_id=note.id)
    await db.commit()


async def drop_closed_drafts(db: AsyncSession) -> int:
    closed = select(AddendumRequest.id).where(AddendumRequest.status != OPEN_STATUS)
    dropped = await db.execute(delete(AddendumDraft).where(AddendumDraft.request_id.in_(closed)))
    return dropped.rowcount or 0


async def save_draft(
    db: AsyncSession, actor: ProviderActor, request_id: str, answers: Sequence[Answer], wording: str | None
) -> str | None:
    request = await session_request(db, actor, request_id)
    if request.purpose != QUESTIONS_PURPOSE or not is_open(request, utcnow()):
        raise Conflict(NOT_OPEN)
    kept = _checked_draft(request.questions, answers)
    words = (wording or "").strip() or None
    if words is not None and len(words) > MAX_WORDING:
        raise Invalid(f"keep the addendum to {MAX_WORDING} characters")
    draft = await db.scalar(select(AddendumDraft).where(AddendumDraft.request_id == request.id))
    if draft is None:
        draft = AddendumDraft(practice_id=request.practice_id, request_id=request.id)
        db.add(draft)
        provider = await db.get_one(Provider, actor.provider_id)
        record_provider_access(db, actor, provider.name, DRAFT_SAVED, note_id=request.note_id)
    draft.answers = [{"key": item.key, "choice": item.choice, "comment": item.comment} for item in kept]
    draft.wording, draft.updated_at = words, utcnow()
    preview = await _preview(db, request, draft)
    await db.commit()
    return preview


def answers_of(stored: Sequence[dict[str, Any]]) -> list[Answer]:
    return [Answer(str(item["key"]), str(item.get("choice") or ""), item.get("comment")) for item in stored]


def signer_label(provider: Provider) -> str:
    return f"{provider.name}, {provider.credential}"


def signing_day(practice: Practice, moment: datetime) -> date:
    return moment.astimezone(zone_named(practice.time_zone)).date()


async def _opened_pdf(db: AsyncSession, actor: ProviderActor, note_id: str) -> Note:
    provider = await db.get_one(Provider, actor.provider_id)
    note = await db.get_one(Note, note_id)
    record_provider_access(db, actor, provider.name, OPENED_PDF, note_id=note.id)
    await db.commit()
    return note


async def _card(
    db: AsyncSession, actor: ProviderActor, owners: tuple[Provider, Practice], request: AddendumRequest
) -> RequestCard:
    provider, practice = owners
    note = await db.get_one(Note, request.note_id)
    draft = await db.scalar(select(AddendumDraft).where(AddendumDraft.request_id == request.id))
    place = await db.get(PlaceOfService, note.place_code)
    return RequestCard(
        request=request,
        note=note,
        texts=current_texts(await note_texts(db, note.id)),
        place_name=place.name if place else None,
        requested_by=await _requested_by(db, request),
        draft=draft,
        preview=_text_for(provider, practice, request, note, draft) if draft else None,
        levels=await level_rows(db, request) if actor.signed_in else None,
    )


async def _requested_by(db: AsyncSession, request: AddendumRequest) -> str | None:
    if request.sent_by is None:
        return BODHA_SENDER
    requester = await db.get(User, request.sent_by)
    return requester.name if requester else None


async def _signed_requests(db: AsyncSession, actor: ProviderActor) -> list[AddendumRequest]:
    if actor.link_id is None:
        waiting = await waiting_requests(db, actor.provider_id, actor.practice_id)
        return [*waiting, *await _recent_level_answers(db, actor)]
    return [
        item
        for item in await link_requests(db, actor.link_id)
        if item.status == "answered" and item.provider_id == actor.provider_id
    ]


async def _recent_level_answers(db: AsyncSession, actor: ProviderActor) -> list[AddendumRequest]:
    rows = await db.scalars(
        select(AddendumRequest).where(
            AddendumRequest.provider_id == actor.provider_id,
            AddendumRequest.practice_id == actor.practice_id,
            AddendumRequest.purpose == LEVEL_CHANGE_PURPOSE,
            AddendumRequest.status == "answered",
            AddendumRequest.answered_at >= utcnow() - PROVIDER_SESSION_LIMIT,
            requests_outside_audits(),
        )
    )
    return list(rows.all())


def _mark_seen(requests: Sequence[AddendumRequest], now: datetime) -> None:
    for request in requests:
        if is_open(request, now):
            request.link_opened_at = request.link_opened_at or now
            request.verified_at = request.verified_at or now


async def _preview(db: AsyncSession, request: AddendumRequest, draft: AddendumDraft) -> str | None:
    provider = await db.get_one(Provider, request.provider_id)
    practice = await db.get_one(Practice, request.practice_id)
    return _text_for(provider, practice, request, await db.get_one(Note, request.note_id), draft)


def _text_for(
    provider: Provider, practice: Practice, request: AddendumRequest, note: Note, draft: AddendumDraft
) -> str | None:
    body = draft.wording or addendum_body(ordered_questions(request.questions), answers_of(draft.answers))
    if not body.strip():
        return None
    header = late_entry_header(
        signer_label(provider), signed_on=signing_day(practice, utcnow()), visit_on=note.service_date
    )
    return signed_text(header, body)


def _checked_draft(questions: Sequence[dict[str, Any]], answers: Sequence[Answer]) -> list[Answer]:
    offered = {str(question["key"]): answer_options(question) for question in questions}
    for answer in answers:
        if answer.key not in offered or (answer.choice and answer.choice not in offered[answer.key]):
            raise Invalid("answer with one of the question's choices")
    return [Answer(item.key, item.choice, (item.comment or "").strip() or None) for item in answers]
