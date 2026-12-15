from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.contracts import ModelClient
from app.ai.errors import ModelError
from app.ai.rule_drafts import DraftAnswer, DraftedRule, DraftRequest, ask_for_rules, draft_request
from app.codes.project_rules import (
    ALL_OF,
    BILLED_CODE_IN,
    EXAM_SYSTEMS_BELOW,
    EXAM_VITALS_ONLY,
    NO_CHECK,
    REQUIRED_ELEMENT_ABSENT,
    checked_params,
)
from app.core.deps import Actor
from app.core.errors import Invalid, Unavailable
from app.core.model_prices import PriceBook
from app.models import new_id
from app.models.quality import RULE_PROPOSED, RULE_SOURCE_LENGTH, AuditProjectRule, AuditRuleDraft
from app.services.audit_log import record_access
from app.services.audit_projects import project_for
from app.services.project_rules import rule_view

__all__ = ["DRAFT_FAILED", "MAX_REQUEST_CHARACTERS", "NOTHING_TO_DRAFT", "draft_rules"]

MAX_REQUEST_CHARACTERS = 2000
NOTHING_TO_DRAFT = "write what Bodha should look for"
DRAFT_FAILED = "Bodha could not turn this into rules just now; try again"
DRAFTED = "drafted project rules"


async def draft_rules(
    db: AsyncSession, actor: Actor, project_id: str, text: str, *, client: ModelClient, prices: PriceBook
) -> dict[str, Any]:
    project = await project_for(db, actor, project_id)
    request = draft_request(text, project.billed_codes)
    if not request.parts:
        raise Invalid(NOTHING_TO_DRAFT)
    try:
        answer, reply = await ask_for_rules(client, request)
    except (ModelError, ValueError) as error:
        raise Unavailable(DRAFT_FAILED) from error
    if reply.schema_applied is False and not answer.rules and not answer.unmapped:
        raise Unavailable(DRAFT_FAILED)
    costing = prices.costing([reply])
    draft = AuditRuleDraft(
        practice_id=project.practice_id,
        project_id=project.id,
        created_by=actor.user.id,
        text=text,
        answer=answer.model_dump(mode="json"),
        model=reply.model,
        input_tokens=reply.input_tokens,
        output_tokens=reply.output_tokens,
        cost_microusd=costing.microusd if costing else None,
        price_snapshot=costing.snapshot if costing else None,
    )
    db.add(draft)
    await db.flush()
    proposed = _proposed_rules(actor, draft, answer, request)
    rules = [rule for _, rule in proposed]
    db.add_all(rules)
    await db.flush()
    record_access(db, actor, DRAFTED, detail=f"project {project.id}: {len(rules)} proposed")
    await db.commit()
    return {
        "rules": [rule_view(rule, 0) for rule in rules],
        "unmapped": _unmapped(answer, request, {part for part, _ in proposed}),
    }


def _unmapped(answer: DraftAnswer, request: DraftRequest, covered: set[int]) -> list[dict[str, str]]:
    named = {part.part: part.reason for part in answer.unmapped if part.part not in covered}
    for index in range(len(request.parts)):
        if index not in covered and index not in named:
            named[index] = NO_CHECK
    return [{"text": request.parts[index], "reason": named[index]} for index in sorted(named)]


def _params(drafted: DraftedRule) -> dict[str, Any]:
    if drafted.kind == EXAM_SYSTEMS_BELOW:
        return {"count": drafted.count}
    if drafted.kind == EXAM_VITALS_ONLY:
        return {"systems": list(drafted.systems)}
    if drafted.kind == BILLED_CODE_IN:
        return {"codes": list(drafted.codes)}
    if drafted.kind == REQUIRED_ELEMENT_ABSENT:
        return {"element": drafted.element}
    return {}


def _rule(
    actor: Actor, draft: AuditRuleDraft, drafted: DraftedRule, params: dict[str, Any], request: DraftRequest
) -> AuditProjectRule | None:
    try:
        checked = checked_params(drafted.kind, params)
    except ValueError:
        return None
    return AuditProjectRule(
        id=new_id(),
        practice_id=draft.practice_id,
        project_id=draft.project_id,
        draft_id=draft.id,
        kind=drafted.kind,
        params=checked,
        source=request.parts[drafted.part][:RULE_SOURCE_LENGTH],
        status=RULE_PROPOSED,
        created_by=actor.user.id,
    )


def _proposed_rules(
    actor: Actor, draft: AuditRuleDraft, answer: DraftAnswer, request: DraftRequest
) -> list[tuple[int, AuditProjectRule]]:
    made: dict[int, tuple[int, AuditProjectRule]] = {}
    for index, drafted in enumerate(answer.rules):
        if drafted.kind != ALL_OF and (rule := _rule(actor, draft, drafted, _params(drafted), request)) is not None:
            made[index] = (drafted.part, rule)
    combined = []
    for drafted in answer.rules:
        if drafted.kind != ALL_OF:
            continue
        parts = [made[index][1].id for index in dict.fromkeys(drafted.combines) if index in made]
        rule = _rule(actor, draft, drafted, {"rule_ids": parts}, request)
        if rule is not None:
            combined.append((drafted.part, rule))
    return [*made.values(), *combined]
