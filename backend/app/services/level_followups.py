from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, replace
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.message_errors import MessageNotSent
from app.adapters.messenger import Messenger
from app.codes.billing_codes import Code
from app.codes.em import lower_em
from app.codes.icd import RELEASES, IcdCatalog, load_release, release_for
from app.core.config import get_settings
from app.core.deps import ProviderActor
from app.models import (
    LEVEL_CHANGE_PURPOSE,
    QUESTIONS_PURPOSE,
    AddendumRequest,
    Analysis,
    ApprovedClaim,
    CodeSet,
    Decision,
    Note,
    Practice,
    Provider,
    ProviderAttestation,
    User,
    utcnow,
)
from app.services.addenda import question_payload
from app.services.audit_guard import refuse_audit_note
from app.services.audit_log import SystemActor, record_provider_access, record_system_access
from app.services.claim_snapshots import original_billed, snapshot_codes
from app.services.code_sets import latest_codes, next_revision
from app.services.compliance_clearance import return_unanswered
from app.services.finding import VISIT_KIND
from app.services.inbox import Notice, notify
from app.services.level_questions import LEVEL_SUPPORT_KEY, level_questions
from app.services.placement import current_findings, received_codes, refresh_placement
from app.services.provider_levels import LOWER, RAISE, stored_direction, visit_code
from app.services.review_actions import rebuild_findings
from app.services.visit_types import follow_billed_codes

__all__ = [
    "ADDENDUM",
    "ANSWERED_NOTICE",
    "ApproverMail",
    "addendum_already_added",
    "ask_for_addendum",
    "cancel_open_request",
    "direction_of",
    "keep_billed_level",
    "mail_approver",
    "on_level_closed",
    "reopen_for_review",
    "tell_approver",
]

logger = logging.getLogger("bodha.levels")
ANSWERED_NOTICE = "level_disagreed"
ADDENDUM = "addendum"
EXPIRY_ACTOR = SystemActor("bodha-levels", "Bodha")
SUPPORT_TOPIC = "Additional documentation for this visit"
SUPPORT_QUESTION = (
    "Is there anything about the problems addressed, the data reviewed or the risk of this visit "
    "that the note does not yet say?"
)
KEEP = "keep"
BILLED = "billed"
KEPT_BY_PROVIDER = "provider"
PROVIDER_ROLE = "provider"
NEWS = {
    "keep": "a provider kept the billed visit level",
    "addendum": "a provider is adding an addendum to support the billed visit level",
}


async def direction_of(db: AsyncSession, request: AddendumRequest) -> str:
    stored = stored_direction(request)
    if stored is not None:
        return stored
    snapshot = await db.get(ApprovedClaim, request.approved_claim_id) if request.approved_claim_id else None
    if snapshot is None:
        return RAISE
    billed = visit_code(original_billed(snapshot))
    approved = visit_code(snapshot_codes(snapshot))
    lowered = billed and approved and billed != approved and lower_em(billed, approved) == approved
    return LOWER if lowered else RAISE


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
    note = await db.get_one(Note, request.note_id)
    await return_unanswered(db, note, request)
    await refresh_placement(db, note)
    await on_level_closed(db, request)


async def keep_billed_level(db: AsyncSession, actor: ProviderActor, note: Note) -> None:
    if note.current_analysis_id is None:
        return
    await _restore_visit_code(db, actor, note)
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


async def _restore_visit_code(db: AsyncSession, actor: ProviderActor, note: Note) -> None:
    billed = await latest_codes(db, note.id, BILLED)
    restored = _with_visit_of(billed, await received_codes(db, note.id))
    if restored == billed:
        return
    db.add(
        CodeSet(
            note_id=note.id,
            kind=BILLED,
            revision=await next_revision(db, CodeSet, note.id, kind=BILLED),
            codes=[code.as_json() for code in restored],
            reason=KEPT_BY_PROVIDER,
            actor_id=actor.user_id,
            actor_role=PROVIDER_ROLE,
        )
    )
    await db.flush()
    await follow_billed_codes(db, note, restored)
    current = await db.get_one(Analysis, note.current_analysis_id)
    release = release_for(note.service_date, RELEASES)
    if current.report is None or release is None:
        return
    icd = IcdCatalog({release: await asyncio.to_thread(load_release, release)})
    await rebuild_findings(db, note, current, restored, icd)


def _with_visit_of(billed: tuple[Code, ...], received: tuple[Code, ...]) -> tuple[Code, ...]:
    now, before = visit_code(billed), visit_code(received)
    if now == before:
        return billed
    if now is None:
        return (*(code for code in received if code.code == before), *billed)
    if before is None:
        return tuple(code for code in billed if code.code != now)
    return tuple(replace(code, code=before) if code.code == now else code for code in billed)


async def reopen_for_review(db: AsyncSession, actor: ProviderActor, note: Note, provider: Provider) -> None:
    if note.status != "approved":
        return
    note.status, note.approved_by, note.approved_at = "ready", None, None
    await refresh_placement(db, note)
    record_provider_access(db, actor, provider.name, "reopened after the provider's answer", note_id=note.id)


async def ask_for_addendum(db: AsyncSession, note: Note, earlier: AddendumRequest) -> AddendumRequest:
    refuse_audit_note(note)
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


@dataclass(frozen=True)
class ApproverMail:
    note_id: str
    to: str
    subject: str
    body: str


async def tell_approver(
    db: AsyncSession, note: Note, request: AddendumRequest, provider: Provider, *, answer: str
) -> ApproverMail | None:
    snapshot = await db.get(ApprovedClaim, request.approved_claim_id) if request.approved_claim_id else None
    approver = await db.get(User, snapshot.approved_by) if snapshot and snapshot.approved_by else None
    if approver is None or approver.status != "active":
        return None
    await notify(db, note.practice_id, [approver.id], Notice(ANSWERED_NOTICE, provider.name, note_id=note.id))
    practice = await db.get_one(Practice, note.practice_id)
    link = f"{get_settings().app_url}/notes/{note.id}?history=1"
    body = f"{practice.name}: {NEWS[answer]} on a visit you approved. Open: {link}"
    return ApproverMail(note.id, approver.email, f"A provider answered at {practice.name}", body)


async def mail_approver(messenger: Messenger, mail: ApproverMail) -> None:
    try:
        await messenger.email(mail.to, subject=mail.subject, body=mail.body)
    except MessageNotSent:
        logger.warning("approver of note %s was not told of the provider's answer", mail.note_id)


async def _gap_questions(db: AsyncSession, note: Note) -> list[dict[str, Any]]:
    visit = next((item for item in await current_findings(db, note) if item.kind == VISIT_KIND), None)
    gaps = level_questions(visit) if visit is not None else []
    if gaps:
        return [question_payload(item, item.title) for item in gaps]
    return [
        {
            "key": LEVEL_SUPPORT_KEY,
            "text": SUPPORT_QUESTION,
            "topic": SUPPORT_TOPIC,
            "section": None,
            "context": [],
            "options": [],
        }
    ]
