from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.contracts import ModelReply, RuleQuestion
from app.ai.prompts.rule_questions import rule_check_overhead
from app.core.deps import Actor
from app.core.errors import EstimateChanged
from app.core.model_prices import MICROUSD_PER_USD, PriceBook
from app.models import VOIDED, Note, NoteText
from app.models.quality import AUDIT_OPEN
from app.models.rule_answers import CHECK_ANSWERED, AuditRuleCheck
from app.services.audit_log import record_access
from app.services.audit_projects import open_project, project_for
from app.services.rule_answers import ACTIVE_CHECKS, NoteToCheck, notes_to_check, queue_rule_checks, rule_questions
from app.services.rule_checks import hold_rules_lock

__all__ = [
    "ANSWER_TOKENS_PER_QUESTION",
    "CHARACTERS_PER_TOKEN",
    "ESTIMATE_CHANGED",
    "RECENT_CHECKS",
    "STARTED",
    "Pending",
    "ShownEstimate",
    "check_estimate",
    "check_progress",
    "costs_more_than_shown",
    "start_checks",
]

RECENT_CHECKS = 200
CHARACTERS_PER_TOKEN = 4
ANSWER_TOKENS_PER_QUESTION = 80
CENTS_PER_USD = 100
STARTED = "started project rule checks"
ESTIMATE_CHANGED = "more notes to check, or a higher cost, than the figure shown; check the new figure and start again"


async def check_progress(db: AsyncSession, actor: Actor, project_id: str) -> dict[str, int]:
    project = await project_for(db, actor, project_id)
    return await _progress(db, project.id)


@dataclass(frozen=True)
class ShownEstimate:
    notes: int
    cents: int | None
    rule_ids: tuple[str, ...]


@dataclass(frozen=True)
class Pending:
    questions: tuple[RuleQuestion, ...]
    notes: dict[str, NoteToCheck]
    cents: int | None


async def check_estimate(
    db: AsyncSession, actor: Actor, project_id: str, prices: PriceBook, model: str
) -> dict[str, Any]:
    project = await project_for(db, actor, project_id)
    if project.status != AUDIT_OPEN:
        return {"notes": 0, "cents": 0, "rule_ids": []}
    pending = await _pending(db, project.id, await rule_questions(db, project.id), prices, model)
    return {
        "notes": len(pending.notes),
        "cents": pending.cents,
        "rule_ids": [question.id for question in pending.questions],
    }


async def start_checks(
    db: AsyncSession, actor: Actor, project_id: str, shown: ShownEstimate, *, prices: PriceBook, model: str
) -> dict[str, int]:
    project = await open_project(db, actor, project_id, held=True)
    await hold_rules_lock(db, project.id)
    asked = [question for question in await rule_questions(db, project.id) if question.id in shown.rule_ids]
    pending = await _pending(db, project.id, asked, prices, model)
    if costs_more_than_shown(len(pending.notes), pending.cents, shown):
        raise EstimateChanged(ESTIMATE_CHANGED)
    queued = await queue_rule_checks(db, actor, project.id, pending.notes)
    record_access(db, actor, STARTED, detail=f"project {project.id}: {queued} notes")
    await db.commit()
    return await _progress(db, project.id)


def costs_more_than_shown(notes: int, cents: int | None, shown: ShownEstimate) -> bool:
    if notes == 0:
        return False
    if notes > shown.notes:
        return True
    if cents is None or shown.cents is None:
        return cents != shown.cents
    return cents > shown.cents


async def _pending(
    db: AsyncSession, project_id: str, questions: Sequence[RuleQuestion], prices: PriceBook, model: str
) -> Pending:
    notes = await notes_to_check(db, project_id, [question.id for question in questions])
    if not notes:
        return Pending(tuple(questions), notes, 0)
    per_note = await _recorded_cost(db)
    if per_note is None:
        per_note = await _modelled_cost(db, project_id, questions, prices, model)
    cents = None if per_note is None else math.ceil(len(notes) * per_note * CENTS_PER_USD / MICROUSD_PER_USD)
    return Pending(tuple(questions), notes, cents)


async def _progress(db: AsyncSession, project_id: str) -> dict[str, int]:
    active = select(AuditRuleCheck.run_id).where(
        AuditRuleCheck.project_id == project_id, AuditRuleCheck.status.in_(ACTIVE_CHECKS)
    )
    finished = func.count().filter(AuditRuleCheck.status.not_in(ACTIVE_CHECKS))
    query = select(func.count(), finished).where(
        AuditRuleCheck.project_id == project_id, AuditRuleCheck.run_id.in_(active)
    )
    total, done = (await db.execute(query)).one()
    return {"done": int(done), "total": int(total)}


async def _recorded_cost(db: AsyncSession) -> Decimal | None:
    recent = (
        select(AuditRuleCheck.cost_microusd)
        .where(AuditRuleCheck.status == CHECK_ANSWERED, AuditRuleCheck.cost_microusd.is_not(None))
        .order_by(AuditRuleCheck.finished_at.desc())
        .limit(RECENT_CHECKS)
        .subquery()
    )
    average = await db.scalar(select(func.avg(recent.c.cost_microusd)))
    return None if average is None else Decimal(average)


async def _modelled_cost(
    db: AsyncSession, project_id: str, questions: Sequence[RuleQuestion], prices: PriceBook, model: str
) -> Decimal | None:
    characters = await db.scalar(
        select(func.avg(func.length(NoteText.text)))
        .join(Note, Note.id == NoteText.note_id)
        .where(Note.project_id == project_id, Note.status != VOIDED, NoteText.source == "document")
    )
    input_tokens = (int(characters or 0) + rule_check_overhead(questions)) // CHARACTERS_PER_TOKEN
    call = ModelReply("", model, input_tokens, ANSWER_TOKENS_PER_QUESTION * len(questions))
    costing = prices.costing([call])
    return None if costing is None else Decimal(costing.microusd)
