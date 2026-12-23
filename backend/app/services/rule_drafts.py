from __future__ import annotations

import hashlib
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.contracts import ModelClient, ModelReply
from app.ai.errors import ModelError
from app.ai.rule_drafts import DraftedRule, DraftOutcome, ask_for_rules, drafted_params
from app.ai.rule_requests import MAX_OFFERED_CODES, MAX_REQUEST_CHARACTERS, DraftRequest, draft_request
from app.codes.project_rules import NOT_SENT, checked_params
from app.core.db import hold_transaction_lock
from app.core.deps import Actor
from app.core.errors import Invalid, Unavailable
from app.core.model_prices import PriceBook
from app.models import new_id, utcnow
from app.models.quality import (
    RULE_PROPOSED,
    RULE_REMOVED,
    RULE_SOURCE_LENGTH,
    AuditPracticeRule,
    AuditProjectRule,
    AuditRuleDraft,
)
from app.services.audit_log import record_access
from app.services.audit_projects import open_project
from app.services.practice_audit_rules import refuse_non_editor
from app.services.rule_lifecycle import rule_view

__all__ = [
    "DRAFT_FAILED",
    "DRAFT_SECONDS",
    "MAX_REQUEST_CHARACTERS",
    "NOTHING_TO_DRAFT",
    "REPEAT_WINDOW",
    "ask_apart",
    "draft_practice_rules",
    "draft_rules",
]

NOTHING_TO_DRAFT = "write what Bodha should look for"
TOO_MANY_CODES = f"name at most {MAX_OFFERED_CODES} billed codes in one request, with the project's own"
DRAFT_FAILED = "Bodha could not turn this into rules just now; try again"
DRAFTED = "drafted project rules"
DRAFTED_FOR_PRACTICE = "drafted practice rules"
DRAFT_SECONDS = 45.0
REPEAT_WINDOW = timedelta(minutes=2)
REPEAT_OF = "repeat_of"
APART = "apart"
DRAFT_LOCK = "rule-draft:{scope}:{text}"
Rule = AuditProjectRule | AuditPracticeRule


@dataclass(frozen=True)
class DraftScope:
    practice_id: str
    project_id: str | None
    billed_codes: list[str] | None
    reopen: Callable[[], Awaitable[object]] | None = None

    @property
    def rules(self) -> type[Rule]:
        return AuditPracticeRule if self.project_id is None else AuditProjectRule

    def key(self) -> str:
        return f"project {self.project_id}" if self.project_id else f"practice {self.practice_id}"


async def draft_rules(
    db: AsyncSession, actor: Actor, project_id: str, text: str, *, client: ModelClient, prices: PriceBook
) -> dict[str, Any]:
    project = await open_project(db, actor, project_id)
    scope = DraftScope(
        project.practice_id, project.id, project.billed_codes, lambda: open_project(db, actor, project_id, held=True)
    )
    return await _draft(db, actor, scope, text, client=client, prices=prices)


async def draft_practice_rules(
    db: AsyncSession, actor: Actor, text: str, *, client: ModelClient, prices: PriceBook
) -> dict[str, Any]:
    refuse_non_editor(actor)
    scope = DraftScope(actor.practice_id, None, None)
    return await _draft(db, actor, scope, text, client=client, prices=prices)


async def ask_apart(
    db: AsyncSession, actor: Actor, text: str, *, client: ModelClient, prices: PriceBook
) -> tuple[DraftOutcome, list[dict[str, str]]]:
    refuse_non_editor(actor)
    scope = DraftScope(actor.practice_id, None, None)
    request = _checked_request(text, scope)
    await db.commit()
    outcome, reply = await _asked(client, request)
    ledger = _ledger(actor, scope, text, (outcome, reply), prices=prices, repeat_of=None)
    ledger.answer = {**ledger.answer, APART: True}
    db.add(ledger)
    return outcome, _unmapped(outcome.unmapped_words, request)


async def _draft(
    db: AsyncSession, actor: Actor, scope: DraftScope, text: str, *, client: ModelClient, prices: PriceBook
) -> dict[str, Any]:
    request = _checked_request(text, scope)
    earlier = await _earlier_draft(db, scope, text)
    if earlier is not None:
        return await _draft_view(db, earlier, request, scope)
    await db.commit()
    outcome, reply = await _asked(client, request)
    if scope.reopen is not None:
        await scope.reopen()
    await hold_transaction_lock(db, DRAFT_LOCK.format(scope=scope.key(), text=_fingerprint(text)))
    earlier = await _earlier_draft(db, scope, text)
    draft = _ledger(actor, scope, text, (outcome, reply), prices=prices, repeat_of=earlier)
    db.add(draft)
    await db.flush()
    rules = [] if earlier is not None else _proposed_rules(actor, draft, outcome)
    db.add_all(rules)
    await db.flush()
    action = DRAFTED if scope.project_id else DRAFTED_FOR_PRACTICE
    record_access(db, actor, action, detail=f"{scope.key()}: {len(rules)} proposed")
    await db.commit()
    if earlier is not None:
        return await _draft_view(db, earlier, request, scope)
    return {"rules": [rule_view(rule, 0) for rule in rules], "unmapped": _unmapped(outcome.unmapped_words, request)}


def _checked_request(text: str, scope: DraftScope) -> DraftRequest:
    request = draft_request(text, scope.billed_codes)
    if not request.text:
        raise Invalid(NOTHING_TO_DRAFT)
    if len(request.codes) > MAX_OFFERED_CODES:
        raise Invalid(TOO_MANY_CODES)
    return request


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


async def _earlier_draft(db: AsyncSession, scope: DraftScope, text: str) -> AuditRuleDraft | None:
    rules = scope.rules
    removed = exists().where(rules.draft_id == AuditRuleDraft.id, rules.status == RULE_REMOVED)
    same_scope = (
        AuditRuleDraft.project_id.is_(None)
        if scope.project_id is None
        else AuditRuleDraft.project_id == scope.project_id
    )
    return await db.scalar(
        select(AuditRuleDraft)
        .where(
            AuditRuleDraft.practice_id == scope.practice_id,
            same_scope,
            AuditRuleDraft.text == text,
            AuditRuleDraft.created_at >= utcnow() - REPEAT_WINDOW,
            ~AuditRuleDraft.answer.has_key(REPEAT_OF),
            ~AuditRuleDraft.answer.has_key(APART),
            ~removed,
        )
        .order_by(AuditRuleDraft.created_at.desc())
        .limit(1)
    )


async def _draft_view(
    db: AsyncSession, draft: AuditRuleDraft, request: DraftRequest, scope: DraftScope
) -> dict[str, Any]:
    kind = scope.rules
    rules = await db.scalars(
        select(kind).where(kind.draft_id == draft.id, kind.status != RULE_REMOVED).order_by(kind.created_at, kind.id)
    )
    said = [(item.get("text") or request.text, item["reason"]) for item in draft.answer.get("unmapped", [])]
    return {"rules": [rule_view(rule, 0) for rule in rules.all()], "unmapped": _unmapped(said, request)}


def _unmapped(said: Iterable[tuple[str, str]], request: DraftRequest) -> list[dict[str, str]]:
    named = [{"text": words, "reason": reason} for words, reason in said]
    return [*named, *({"text": text, "reason": NOT_SENT} for text in request.left_out)]


def _ledger(
    actor: Actor,
    scope: DraftScope,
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
        practice_id=scope.practice_id,
        project_id=scope.project_id,
        created_by=actor.user.id,
        text=text,
        answer=record,
        model=reply.model,
        input_tokens=reply.input_tokens,
        output_tokens=reply.output_tokens,
        cost_microusd=costing.microusd if costing else None,
        price_snapshot=costing.snapshot if costing else None,
    )


def _rule(actor: Actor, draft: AuditRuleDraft, drafted: DraftedRule) -> Rule:
    scope = {} if draft.project_id is None else {"project_id": draft.project_id}
    kind = AuditPracticeRule if draft.project_id is None else AuditProjectRule
    return kind(
        id=new_id(),
        practice_id=draft.practice_id,
        **scope,
        draft_id=draft.id,
        kind=drafted.kind,
        params=checked_params(drafted.kind, drafted_params(drafted)),
        source=drafted.source[:RULE_SOURCE_LENGTH],
        status=RULE_PROPOSED,
        created_by=actor.user.id,
    )


def _proposed_rules(actor: Actor, draft: AuditRuleDraft, outcome: DraftOutcome) -> list[Rule]:
    return [_rule(actor, draft, drafted) for _, drafted in outcome.rules]
