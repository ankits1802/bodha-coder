from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.messenger import Messenger
from app.adapters.seal_keys import RecordSigner
from app.codes.billing_codes import Code
from app.codes.em import em_ladder, is_em_code, lower_em
from app.core.config import get_settings
from app.core.deps import Actor, ProviderActor
from app.core.errors import Conflict, Invalid
from app.models import LEVEL_CHANGE_PURPOSE, AddendumRequest, ApprovedClaim, Note, Provider, utcnow
from app.services.attestations import (
    ALREADY_ANSWERED,
    LEVEL_ATTESTATION,
    Statement,
    checked_wording,
    record_attestation,
)
from app.services.audit_log import record_access, record_provider_access
from app.services.claim_snapshots import original_billed, snapshot_codes
from app.services.finding import VISIT_KIND, Finding
from app.services.level_followups import (
    ADDENDUM,
    addendum_already_added,
    ask_for_addendum,
    direction_of,
    keep_billed_level,
    reopen_for_review,
    tell_approver,
)
from app.services.provider_channels import reachable_channel
from app.services.provider_levels import LOWER, RAISE
from app.services.provider_links import is_open
from app.services.provider_session import session_request
from app.services.sealing import provider_signer, seal_attestation
from app.services.signatures import SignatureChoice, provider_signature

__all__ = [
    "ACCEPT_ONLY_LEVEL_CHANGES",
    "ANSWERS_BY_DIRECTION",
    "LEVEL_ANSWERS",
    "LEVEL_KEY",
    "LevelAnswer",
    "answer_level_change",
    "answers_for",
    "level_change",
    "level_request",
    "level_steps",
    "level_text",
    "level_view",
    "offered_answers",
    "shown_text",
]

logger = logging.getLogger("bodha.levels")
LEVEL_KEY = "level_change"
ANSWERS_BY_DIRECTION = {
    LOWER: {"accept": "Accept the approved level", "addendum": "Add an addendum"},
    RAISE: {"approve": "Approve the higher level", "keep": "Keep the billed level"},
}
LEVEL_ANSWERS = {**ANSWERS_BY_DIRECTION[LOWER], **ANSWERS_BY_DIRECTION[RAISE]}
ACCEPT_ONLY_LEVEL_CHANGES: frozenset[tuple[str, str]] = frozenset({("99310", "99309")})
NO_LEVEL = "none"
ACTIONS = {
    "accept": "accepted the approved visit level",
    "addendum": "chose to add an addendum",
    "approve": "approved the higher visit level",
    "keep": "kept the billed visit level",
}
RAISING_ACTIONS = ("raise", "add")
LOWERING_ACTIONS = ("lower", "replace")
NOT_ASKED = "provider not asked: no contact on file"
UNREACHABLE = "the provider has no email or phone on file; add one or keep the billed level"


LevelPair = tuple[str | None, str | None]


@dataclass(frozen=True)
class LevelAnswer:
    request_id: str
    answer: str
    comment: str | None
    confirmed: bool
    attestation: str | None
    signature: SignatureChoice


def level_change(billed: Sequence[Code], approved: Sequence[Code]) -> LevelPair | None:
    before, after = _visit_code(billed), _visit_code(approved)
    return None if before == after else (before, after)


def level_steps(change: LevelPair) -> list[str]:
    billed, approved = change
    ladder = [code for code, _ in em_ladder(billed or "")]
    if billed is None or approved not in ladder:
        return []
    low, high = sorted((ladder.index(billed), ladder.index(approved)))
    return ladder[max(low - 1, 0) : high + 2]


def level_text(billed: str | None, approved: str | None, service_date: date) -> str:
    return (
        f"Visit of {service_date.strftime('%d %b %Y')}\n"
        f"Billed level: {billed or NO_LEVEL}\n"
        f"Approved level: {approved or NO_LEVEL}"
    )


def shown_text(request: AddendumRequest) -> str:
    question = request.questions[0]
    quotes = [f"“{quote}”" for quote in question.get("context") or []]
    return "\n".join([question["text"], *(["Evidence from the note:", *quotes] if quotes else [])])


async def level_view(db: AsyncSession, request: AddendumRequest) -> dict[str, Any] | None:
    if request.purpose != LEVEL_CHANGE_PURPOSE or request.approved_claim_id is None:
        return None
    change = await _request_change(db, request)
    direction = await direction_of(db, request)
    return {
        "billed": change[0],
        "approved": change[1],
        "shown": shown_text(request),
        "direction": direction,
        "answers": list(answers_for(request, direction, change)),
        "steps": level_steps(change),
    }


def answers_for(request: AddendumRequest, direction: str, change: LevelPair) -> dict[str, str]:
    used = bool(request.questions and request.questions[0].get("addendum_used"))
    return offered_answers(direction, change, addendum_used=used)


def offered_answers(direction: str, change: LevelPair, *, addendum_used: bool) -> dict[str, str]:
    capped = addendum_used or change in ACCEPT_ONLY_LEVEL_CHANGES
    allowed = ANSWERS_BY_DIRECTION[direction]
    return {key: label for key, label in allowed.items() if not (capped and key == ADDENDUM)}


async def level_request(
    db: AsyncSession,
    actor: Actor,
    note: Note,
    *,
    snapshot: ApprovedClaim,
    findings: list[Finding],
) -> AddendumRequest | None:
    practice = actor.own_practice
    change = level_change(original_billed(snapshot), snapshot_codes(snapshot))
    if change is None:
        return None
    direction = _direction(change, findings)
    if not (practice.ask_raise_approval if direction == RAISE else practice.ask_lower_acceptance):
        return None
    provider = await db.get_one(Provider, note.provider_id)
    channel = reachable_channel(provider)
    if channel is None:
        _not_asked(db, actor, note, direction)
        return None
    used = await addendum_already_added(db, note.id)
    question = _level_question(note, findings, change=change, direction=direction, addendum_used=used)
    request = _level_request(note, provider, snapshot=snapshot, question=question)
    request.channel, request.sent_by, request.notify_at = channel, actor.user.id, utcnow()
    db.add(request)
    await db.flush()
    before, after = change
    detail = f"{before or NO_LEVEL} to {after or NO_LEVEL}"
    record_access(db, actor, "asked provider about the visit level", note_id=note.id, detail=detail)
    return request


def _not_asked(db: AsyncSession, actor: Actor, note: Note, direction: str) -> None:
    if direction == RAISE:
        raise Conflict(UNREACHABLE)
    record_access(db, actor, NOT_ASKED, note_id=note.id)


def _direction(change: LevelPair, findings: list[Finding]) -> str:
    em = next((item for item in findings if item.kind == VISIT_KIND), None)
    if em is None or em.code_before != change[0]:
        return change_direction(change)
    if em.action in RAISING_ACTIONS or em.detail.get("pays_more"):
        return RAISE
    if em.action in LOWERING_ACTIONS:
        return LOWER
    return change_direction(change)


def change_direction(change: LevelPair) -> str:
    before, after = change
    if before and after and before != after and lower_em(before, after) == after:
        return LOWER
    return RAISE


def _level_question(
    note: Note, findings: list[Finding], *, change: LevelPair, direction: str, addendum_used: bool
) -> dict[str, Any]:
    em = next((item for item in findings if item.kind == VISIT_KIND), None)
    return {
        "key": LEVEL_KEY,
        "text": level_text(change[0], change[1], note.service_date),
        "context": list(em.evidence) if em else [],
        "options": list(offered_answers(direction, change, addendum_used=addendum_used).values()),
        "direction": direction,
        "addendum_used": addendum_used,
    }


def _level_request(
    note: Note, provider: Provider, *, snapshot: ApprovedClaim, question: dict[str, Any]
) -> AddendumRequest:
    return AddendumRequest(
        practice_id=note.practice_id,
        note_id=note.id,
        analysis_id=note.current_analysis_id,
        provider_id=provider.id,
        questions=[question],
        expires_at=utcnow() + timedelta(hours=get_settings().addendum_link_hours),
        hold_claim=True,
        purpose=LEVEL_CHANGE_PURPOSE,
        approved_claim_id=snapshot.id,
    )


async def answer_level_change(
    db: AsyncSession, messenger: Messenger, signer: RecordSigner, actor: ProviderActor, reply: LevelAnswer
) -> AddendumRequest:
    found = await session_request(db, actor, reply.request_id)
    request = await db.get_one(AddendumRequest, found.id, with_for_update=True, populate_existing=True)
    if request.purpose != LEVEL_CHANGE_PURPOSE:
        raise Conflict("answer the questions with the addendum form instead")
    if not is_open(request, utcnow()):
        raise Conflict(ALREADY_ANSWERED)
    note, provider = await db.get_one(Note, request.note_id), await db.get_one(Provider, request.provider_id)
    allowed = answers_for(request, await direction_of(db, request), await _request_change(db, request))
    comment = _checked_reply(reply, allowed)
    wording = checked_wording(LEVEL_ATTESTATION, reply.attestation)
    signature = await provider_signature(db, actor, reply.signature)
    request.answers = [{"key": LEVEL_KEY, "choice": LEVEL_ANSWERS[reply.answer], "comment": comment}]
    request.status, request.answered_at = "answered", utcnow()
    statement = Statement(wording, shown_text(request), reply.answer, comment)
    attestation = await record_attestation(db, actor, request, statement)
    await seal_attestation(db, signer, provider_signer(actor, provider, signature), attestation, note)
    record_provider_access(db, actor, provider.name, ACTIONS[reply.answer], note_id=note.id)
    await _follow_up(db, messenger, actor, (note, provider, request), reply.answer)
    await db.commit()
    return request


async def _follow_up(
    db: AsyncSession,
    messenger: Messenger,
    actor: ProviderActor,
    subject: tuple[Note, Provider, AddendumRequest],
    answer: str,
) -> None:
    note, provider, request = subject
    if answer not in ("keep", "addendum"):
        return
    if answer == "keep":
        await keep_billed_level(db, actor, note)
    await reopen_for_review(db, actor, note, provider)
    if answer == "addendum":
        await ask_for_addendum(db, note, request)
    await tell_approver(db, messenger, note, request, provider, answer=answer)


def _checked_reply(reply: LevelAnswer, allowed: dict[str, str]) -> str | None:
    if reply.answer not in allowed:
        raise Invalid(f"answer {' or '.join(allowed)}")
    if not reply.confirmed:
        raise Invalid("confirm you reviewed the levels and the evidence")
    return (reply.comment or "").strip() or None


async def _request_change(db: AsyncSession, request: AddendumRequest) -> LevelPair:
    if request.approved_claim_id is None:
        return None, None
    snapshot = await db.get_one(ApprovedClaim, request.approved_claim_id)
    return level_change(original_billed(snapshot), snapshot_codes(snapshot)) or (None, None)


def _visit_code(codes: Sequence[Code]) -> str | None:
    return next((code.code for code in codes if code.type == "CPT" and is_em_code(code.code)), None)
