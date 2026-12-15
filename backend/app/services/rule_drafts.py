from __future__ import annotations

import hashlib
from collections.abc import Iterable
from datetime import timedelta
from typing import Any

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.contracts import ModelClient, ModelReply
from app.ai.errors import ModelError
from app.ai.rule_drafts import DraftedRule, DraftOutcome, ask_for_rules, drafted_params
from app.ai.rule_requests import MAX_OFFERED_CODES, DraftRequest, draft_request
from app.codes.project_rules import ALL_OF, NOT_SENT, checked_params
from app.core.db import hold_transaction_lock
from app.core.deps import Actor
from app.core.errors import Invalid, Unavailable
from app.core.model_prices import PriceBook
from app.models import new_id, utcnow
from app.models.quality import (
    RULE_PROPOSED,
    RULE_REMOVED,
    RULE_SOURCE_LENGTH,
    AuditProject,
    AuditProjectRule,
    AuditRuleDraft,
)
from app.services.audit_log import record_access
from app.services.audit_projects import open_project
from app.services.project_rules import rule_view

__all__ = [
    "DRAFT_FAILED",
    "DRAFT_SECONDS",
    "MAX_REQUEST_CHARACTERS",
    "NOTHING_TO_DRAFT",
    "REPEAT_WINDOW",
    "draft_rules",
]

MAX_REQUEST_CHARACTERS = 2000
NOTHING_TO_DRAFT = "write what Bodha should look for"
TOO_MANY_CODES = f"name at most {MAX_OFFERED_CODES} billed codes in one request, with the project's own"
DRAFT_FAILED = "Bodha could not turn this into rules just now; try again"
DRAFTED = "drafted project rules"
DRAFT_SECONDS = 45.0
REPEAT_WINDOW = timedelta(minutes=2)
REPEAT_OF = "repeat_of"
DRAFT_LOCK = "rule-draft:{project}:{text}"


async def draft_rules(
    db: AsyncSession, actor: Actor, project_id: str, text: str, *, client: ModelClient, prices: PriceBook
) -> dict[str, Any]:
    project = await open_project(db, actor, project_id)
    request = draft_request(text, project.billed_codes)
    if not request.parts:
        raise Invalid(NOTHING_TO_DRAFT)
    if len(request.codes) > MAX_OFFERED_CODES:
        raise Invalid(TOO_MANY_CODES)
    earlier = await _earlier_draft(db, project.id, text)
    if earlier is not None:
        return await _draft_view(db, earlier, request)
    await db.commit()
    outcome, reply = await _asked(client, request)
    project = await open_project(db, actor, project.id)
    await hold_transaction_lock(db, DRAFT_LOCK.format(project=project.id, text=_fingerprint(text)))
    earlier = await _earlier_draft(db, project.id, text)
    draft = _ledger(actor, project, text, (outcome, reply), prices=prices, repeat_of=earlier)
    db.add(draft)
    await db.flush()
    rules = [] if earlier is not None else _proposed_rules(actor, draft, outcome, request)
    db.add_all(rules)
    await db.flush()
    record_access(db, actor, DRAFTED, detail=f"project {project.id}: {len(rules)} proposed")
    await db.commit()
    if earlier is not None:
        return await _draft_view(db, earlier, request)
    return {"rules": [rule_view(rule, 0) for rule in rules], "unmapped": _unmapped(outcome.unmapped, request)}


async def _asked(client: ModelClient, request: DraftRequest) -> tuple[DraftOutcome, ModelReply]:
    try:
        outcome, reply = await ask_for_rules(client, request, seconds=DRAFT_SECONDS)
    except (ModelError, ValueError, TimeoutError) as error:
        raise Unavailable(DRAFT_FAILED) from error
    if reply.schema_applied is False:
        raise Unavailable(DRAFT_FAILED)
    return outcome, reply


def _fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


async def _earlier_draft(db: AsyncSession, project_id: str, text: str) -> AuditRuleDraft | None:
    removed = exists().where(AuditProjectRule.draft_id == AuditRuleDraft.id, AuditProjectRule.status == RULE_REMOVED)
    return await db.scalar(
        select(AuditRuleDraft)
        .where(
            AuditRuleDraft.project_id == project_id,
            AuditRuleDraft.text == text,
            AuditRuleDraft.created_at >= utcnow() - REPEAT_WINDOW,
            ~AuditRuleDraft.answer.has_key(REPEAT_OF),
            ~removed,
        )
        .order_by(AuditRuleDraft.created_at.desc())
        .limit(1)
    )


async def _draft_view(db: AsyncSession, draft: AuditRuleDraft, request: DraftRequest) -> dict[str, Any]:
    rules = await db.scalars(
        select(AuditProjectRule)
        .where(AuditProjectRule.draft_id == draft.id, AuditProjectRule.status != RULE_REMOVED)
        .order_by(AuditProjectRule.created_at, AuditProjectRule.id)
    )
    said = [(item["part"], item["reason"]) for item in draft.answer.get("unmapped", [])]
    return {"rules": [rule_view(rule, 0) for rule in rules.all()], "unmapped": _unmapped(said, request)}


def _unmapped(said: Iterable[tuple[int, str]], request: DraftRequest) -> list[dict[str, str]]:
    named = [{"text": request.parts[part], "reason": reason} for part, reason in said if part < len(request.parts)]
    return [*named, *({"text": text, "reason": NOT_SENT} for text in request.left_out)]


def _ledger(
    actor: Actor,
    project: AuditProject,
    text: str,
    answered: tuple[DraftOutcome, ModelReply],
    *,
    prices: PriceBook,
    repeat_of: AuditRuleDraft | None,
) -> AuditRuleDraft:
    outcome, reply = answered
    costing = prices.costing([reply])
    record = outcome.record() if repeat_of is None else {**outcome.record(), REPEAT_OF: repeat_of.id}
    return AuditRuleDraft(
        practice_id=project.practice_id,
        project_id=project.id,
        created_by=actor.user.id,
        text=text,
        answer=record,
        model=reply.model,
        input_tokens=reply.input_tokens,
        output_tokens=reply.output_tokens,
        cost_microusd=costing.microusd if costing else None,
        price_snapshot=costing.snapshot if costing else None,
    )


def _rule(
    actor: Actor, draft: AuditRuleDraft, drafted: DraftedRule, params: dict[str, Any], request: DraftRequest
) -> AuditProjectRule:
    return AuditProjectRule(
        id=new_id(),
        practice_id=draft.practice_id,
        project_id=draft.project_id,
        draft_id=draft.id,
        kind=drafted.kind,
        params=checked_params(drafted.kind, params),
        source=request.parts[drafted.part][:RULE_SOURCE_LENGTH],
        status=RULE_PROPOSED,
        created_by=actor.user.id,
    )


def _proposed_rules(
    actor: Actor, draft: AuditRuleDraft, outcome: DraftOutcome, request: DraftRequest
) -> list[AuditProjectRule]:
    made: dict[int, AuditProjectRule] = {
        position: _rule(actor, draft, drafted, drafted_params(drafted), request)
        for position, drafted in outcome.rules
        if drafted.kind != ALL_OF
    }
    combined = [
        _rule(actor, draft, drafted, {"rule_ids": [made[part].id for part in dict.fromkeys(drafted.combines)]}, request)
        for _, drafted in outcome.rules
        if drafted.kind == ALL_OF
    ]
    return [*made.values(), *combined]
