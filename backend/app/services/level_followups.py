from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.message_errors import MessageNotSent
from app.adapters.messenger import Messenger
from app.codes.billing_codes import Code
from app.codes.em import is_em_code, lower_em
from app.core.config import get_settings
from app.core.deps import ProviderActor
from app.models import (
    LEVEL_CHANGE_PURPOSE,
    QUESTIONS_PURPOSE,
    AddendumRequest,
    ApprovedClaim,
    Decision,
    Note,
    Practice,
    Provider,
    ProviderAttestation,
    User,
    utcnow,
)
from app.services.addenda import question_payload
from app.services.audit_log import SystemActor, record_provider_access, record_system_access
from app.services.claim_snapshots import original_billed, snapshot_codes
from app.services.finding import VISIT_KIND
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
    "cancel_open_request",
    "direction_of",
    "keep_billed_level",
    "stored_direction",
    "on_level_closed",
    "reopen_for_review",
    "tell_approver",
]

logger = logging.getLogger("bodha.levels")
ANSWERED_NOTICE = "level_disagreed"
LOWER, RAISE = "lower", "raise"
ADDENDUM = "addendum"
EXPIRY_ACTOR = SystemActor("bodha-levels", "Bodha")
SUPPORT_KEY = "level_support"
SUPPORT_QUESTION = (
    "Is there anything about the problems addressed, the data reviewed or the risk of this visit "
    "that the note does not yet say?"
)
KEEP = "keep"
PROVIDER_ROLE = "provider"
NEWS = {
    "keep": "a provider kept the billed visit level",
    "addendum": "a provider is adding an addendum to support the billed visit level",
}


def stored_direction(request: AddendumRequest) -> str | None:
    stored = request.questions[0].get("direction") if request.questions else None
    return stored if stored in (LOWER, RAISE) else None


async def direction_of(db: AsyncSession, request: AddendumRequest) -> str:
    stored = stored_direction(request)
    if stored is not None:
        return stored
    snapshot = await db.get(ApprovedClaim, request.approved_claim_id) if request.approved_claim_id else None
    if snapshot is None:
        return RAISE
    billed = _visit_code(list(original_billed(snapshot)))
    approved = _visit_code(list(snapshot_codes(snapshot)))
    lowered = billed and approved and billed != approved and lower_em(billed, approved) == approved
    return LOWER if lowered else RAISE


def _visit_code(codes: list[Code]) -> str | None:
    return next((code.code for code in codes if code.type == "CPT" and is_em_code(code.code)), None)


async def addendum_already_added(db: AsyncSession, note_id: str) -> bool:
    found = await db.scalar(
        select(ProviderAttestation.id)
        .where(ProviderAttestation.note_id == note_id, ProviderAttestation.answer == ADDENDUM)
        .limit(1)
    )
    return found is not None


async def on_level_closed(db: AsyncSession, request: AddendumRequest) -> None:
    if request.purpose != LEVEL_CHANGE_PURPOSE or await direction_of(db, request) != RAISE:
        return
    note = await db.get_one(Note, request.note_id)
    if note.status != "approved":
        return
    note.status, note.approved_by, note.approved_at = "ready", None, None
    await refresh_placement(db, note)
    detail = "the higher level closed without the provider's approval"
    record_system_access(db, EXPIRY_ACTOR, note.practice_id, "reopened", note_id=note.id, detail=detail)


async def cancel_open_request(db: AsyncSession, request: AddendumRequest) -> None:
    request.status, request.cancelled_at = "cancelled", utcnow()
    await db.flush()
    await refresh_placement(db, await db.get_one(Note, request.note_id))
    await on_level_closed(db, request)


async def keep_billed_level(db: AsyncSession, actor: ProviderActor, note: Note) -> None:
    if note.current_analysis_id is None:
        return
    db.add(
        Decision(
            note_id=note.id,
            analysis_id=note.current_analysis_id,
            suggestion_key=VISIT_KIND,
            choice=KEEP,
            actor_id=actor.user_id,
            actor_role=PROVIDER_ROLE,
        )
    )
    await db.flush()


async def reopen_for_review(db: AsyncSession, actor: ProviderActor, note: Note, provider: Provider) -> None:
    if note.status != "approved":
        return
    note.status, note.approved_by, note.approved_at = "ready", None, None
    await refresh_placement(db, note)
    record_provider_access(db, actor, provider.name, "reopened after the provider's answer", note_id=note.id)


async def ask_for_addendum(db: AsyncSession, note: Note, earlier: AddendumRequest) -> AddendumRequest:
    questions = await _gap_questions(db, note)
    request = AddendumRequest(
        practice_id=note.practice_id,
        note_id=note.id,
        analysis_id=note.current_analysis_id,
        provider_id=earlier.provider_id,
        questions=questions,
        channel=earlier.channel,
        expires_at=utcnow() + timedelta(hours=get_settings().addendum_link_hours),
        hold_claim=True,
        follows_request_id=earlier.id,
        notify_at=utcnow(),
        purpose=QUESTIONS_PURPOSE,
    )
    db.add(request)
    await db.flush()
    await refresh_placement(db, note)
    detail = f"{len(questions)} questions after the provider chose an addendum"
    record_system_access(db, EXPIRY_ACTOR, note.practice_id, "asked provider", note_id=note.id, detail=detail)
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


async def _gap_questions(db: AsyncSession, note: Note) -> list[dict[str, Any]]:
    visit = next((item for item in await current_findings(db, note) if item.kind == VISIT_KIND), None)
    gaps = level_questions(visit) if visit is not None else []
    if gaps:
        return [question_payload(item, item.title) for item in gaps]
    return [
        {
            "key": SUPPORT_KEY,
            "text": SUPPORT_QUESTION,
            "topic": "Visit level",
            "section": None,
            "context": [],
            "options": [],
        }
    ]
