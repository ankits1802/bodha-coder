from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.message_errors import MessageNotSent
from app.adapters.messenger import Messenger
from app.core.config import get_settings
from app.core.deps import ProviderActor
from app.models import (
    LEVEL_CHANGE_PURPOSE,
    QUESTIONS_PURPOSE,
    AddendumRequest,
    ApprovedClaim,
    Note,
    Practice,
    Provider,
    ProviderAttestation,
    User,
    utcnow,
)
from app.services.addenda import question_payload
from app.services.audit_log import SystemActor, record_provider_access, record_system_access
from app.services.inbox import Notice, notify
from app.services.level_questions import level_questions
from app.services.placement import current_findings, refresh_placement

__all__ = [
    "ADDENDUM",
    "ANSWERED_NOTICE",
    "LOWER",
    "RAISE",
    "addendum_already_added",
    "ask_for_addendum",
    "direction_of",
    "on_level_expired",
    "reopen_for_review",
    "tell_approver",
]

logger = logging.getLogger("bodha.levels")
ANSWERED_NOTICE = "level_disagreed"
LOWER, RAISE = "lower", "raise"
ADDENDUM = "addendum"
EXPIRY_ACTOR = SystemActor("bodha-levels", "Bodha")
SUPPORT_KEY = "level_support"
VISIT_KIND = "em"
NEWS = {
    "keep": "a provider kept the billed visit level",
    "addendum": "a provider is adding an addendum to support the billed visit level",
}


def direction_of(request: AddendumRequest) -> str:
    stored = request.questions[0].get("direction") if request.questions else None
    return stored if stored in (LOWER, RAISE) else LOWER


async def addendum_already_added(db: AsyncSession, note_id: str) -> bool:
    found = await db.scalar(
        select(ProviderAttestation.id)
        .where(ProviderAttestation.note_id == note_id, ProviderAttestation.answer == ADDENDUM)
        .limit(1)
    )
    return found is not None


async def on_level_expired(db: AsyncSession, request: AddendumRequest) -> None:
    if request.purpose != LEVEL_CHANGE_PURPOSE or direction_of(request) != RAISE:
        return
    note = await db.get_one(Note, request.note_id)
    if note.status != "approved":
        return
    note.status, note.approved_by, note.approved_at = "ready", None, None
    await refresh_placement(db, note)
    detail = "the provider did not approve the higher level in time"
    record_system_access(db, EXPIRY_ACTOR, note.practice_id, "reopened", note_id=note.id, detail=detail)


async def reopen_for_review(db: AsyncSession, actor: ProviderActor, note: Note, provider: Provider) -> None:
    if note.status != "approved":
        return
    note.status, note.approved_by, note.approved_at = "ready", None, None
    await refresh_placement(db, note)
    record_provider_access(db, actor, provider.name, "reopened after the provider's answer", note_id=note.id)


async def ask_for_addendum(
    db: AsyncSession, note: Note, earlier: AddendumRequest, billed: str | None
) -> AddendumRequest:
    questions = await _gap_questions(db, note, billed)
    request = AddendumRequest(
        practice_id=note.practice_id,
        note_id=note.id,
        analysis_id=note.current_analysis_id,
        provider_id=earlier.provider_id,
        questions=questions,
        channel=earlier.channel,
        expires_at=utcnow() + timedelta(hours=get_settings().addendum_link_hours),
        hold_claim=True,
        sent_by=earlier.sent_by,
        notify_at=utcnow(),
        purpose=QUESTIONS_PURPOSE,
    )
    db.add(request)
    await db.flush()
    await refresh_placement(db, note)
    return request


async def tell_approver(
    db: AsyncSession, messenger: Messenger, note: Note, request: AddendumRequest, provider: Provider, *, answer: str
) -> None:
    snapshot = await db.get(ApprovedClaim, request.approved_claim_id) if request.approved_claim_id else None
    approver = await db.get(User, snapshot.approved_by) if snapshot and snapshot.approved_by else None
    if approver is None or approver.status != "active":
        return
    await notify(db, note.practice_id, [approver.id], Notice(ANSWERED_NOTICE, provider.name, note_id=note.id))
    practice = await db.get_one(Practice, note.practice_id)
    link = f"{get_settings().app_url}/notes/{note.id}?history=1"
    body = f"{practice.name}: {NEWS[answer]} on a visit you approved. Open: {link}"
    try:
        await messenger.email(approver.email, subject=f"A provider answered at {practice.name}", body=body)
    except MessageNotSent:
        logger.warning("approver of note %s was not told of the provider's answer", note.id)


async def _gap_questions(db: AsyncSession, note: Note, billed: str | None) -> list[dict[str, Any]]:
    visit = next((item for item in await current_findings(db, note) if item.kind == VISIT_KIND), None)
    gaps = level_questions(visit) if visit is not None else []
    if gaps:
        return [question_payload(item, item.title) for item in gaps]
    text = f"What in this visit supports {billed}?" if billed else "What in this visit supports the billed level?"
    return [{"key": SUPPORT_KEY, "text": text, "topic": "Visit level", "section": None, "context": [], "options": []}]
