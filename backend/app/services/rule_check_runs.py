from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.contracts import BilledCode, ModelClient, ModelReply, ReviewInputs, RuleQuestion
from app.ai.rule_questions import RuleCheckOutcome, ask_rule_checks
from app.codes.billing_codes import Code
from app.codes.places import setting_for
from app.codes.project_rules import in_code_scope
from app.core.deps import ACTIVE_PRACTICE_STATUSES
from app.core.model_prices import PriceBook
from app.models import VOIDED, Analysis, Note, Practice, utcnow
from app.models.rule_answers import (
    CHECK_ANSWERED,
    CHECK_ERROR_LENGTH,
    CHECK_FAILED,
    CHECK_QUEUED,
    CHECK_RUNNING,
    CHECK_SKIPPED,
    AuditRuleCheck,
)
from app.services.audit_projects import held_open
from app.services.code_sets import latest_codes
from app.services.job_control import retry_delay
from app.services.note_source import joined_text
from app.services.note_texts import current_texts, note_texts
from app.services.rule_answers import answers_for_notes, rule_questions, rule_specs, store_check_answers
from app.services.rule_checks import evaluate_read_note, hold_rules_lock

__all__ = [
    "STOPPED_WHILE_CHECKING",
    "CheckFailure",
    "add_check_spend",
    "claim_check",
    "fail_check",
    "hand_back_check",
    "recover_stale_checks",
    "run_check",
]

STOPPED_WHILE_CHECKING = "worker stopped while checking"


@dataclass(frozen=True)
class CheckFailure:
    reason: str
    retry_in: timedelta | None
    postpone_by: timedelta | None
    spent: tuple[ModelReply, ...]
    most_postpones: int


@dataclass(frozen=True)
class CheckAsk:
    inputs: ReviewInputs
    analysis_id: str
    text: str
    billed: tuple[Code, ...]
    audit: dict[str, Any] | None


async def claim_check(db: AsyncSession) -> AuditRuleCheck | None:
    check = await _first_free(db, await _fair_checks(db)) or await db.scalar(
        _claimable().order_by(AuditRuleCheck.requested_at, AuditRuleCheck.id).limit(1)
    )
    if check is None:
        return None
    check.status, check.started_at, check.attempts = CHECK_RUNNING, utcnow(), check.attempts + 1
    await db.commit()
    return check


def _waiting() -> tuple[Any, ...]:
    return (
        AuditRuleCheck.status == CHECK_QUEUED,
        AuditRuleCheck.requested_at <= utcnow(),
        Practice.status.in_(ACTIVE_PRACTICE_STATUSES),
    )


def _claimable() -> Select[tuple[AuditRuleCheck]]:
    return (
        select(AuditRuleCheck)
        .join(Practice, Practice.id == AuditRuleCheck.practice_id)
        .where(*_waiting())
        .with_for_update(skip_locked=True, of=AuditRuleCheck)
    )


async def _fair_checks(db: AsyncSession) -> list[str]:
    running = (
        select(AuditRuleCheck.practice_id, func.count().label("running"))
        .where(AuditRuleCheck.status == CHECK_RUNNING)
        .group_by(AuditRuleCheck.practice_id)
        .subquery()
    )
    oldest = (
        select(AuditRuleCheck.id, AuditRuleCheck.requested_at, AuditRuleCheck.practice_id)
        .join(Practice, Practice.id == AuditRuleCheck.practice_id)
        .where(*_waiting())
        .ext(distinct_on(AuditRuleCheck.practice_id))
        .order_by(AuditRuleCheck.practice_id, AuditRuleCheck.requested_at, AuditRuleCheck.id)
        .subquery()
    )
    rows = await db.scalars(
        select(oldest.c.id)
        .outerjoin(running, running.c.practice_id == oldest.c.practice_id)
        .order_by(func.coalesce(running.c.running, 0), oldest.c.requested_at, oldest.c.id)
    )
    return list(rows.all())


async def _first_free(db: AsyncSession, check_ids: list[str]) -> AuditRuleCheck | None:
    for check_id in check_ids:
        found = await db.scalar(_claimable().where(AuditRuleCheck.id == check_id))
        if found is not None:
            return found
    return None


async def _practice_active(db: AsyncSession, practice_id: str) -> bool:
    return await db.scalar(select(Practice.status).where(Practice.id == practice_id)) in ACTIVE_PRACTICE_STATUSES


async def run_check(db: AsyncSession, check: AuditRuleCheck, client: ModelClient, prices: PriceBook) -> None:
    claimed_at = check.started_at
    ask = await _check_inputs(db, check)
    if ask is None:
        check.status, check.finished_at = CHECK_SKIPPED, utcnow()
        await db.commit()
        return
    await db.commit()
    outcome = await ask_rule_checks(client, ask.inputs)
    if not await _still_claimed(db, check.id, claimed_at):
        await db.rollback()
        return
    await _keep_outcome(db, check, ask, outcome, prices)
    await db.commit()


async def _keep_outcome(
    db: AsyncSession, check: AuditRuleCheck, ask: CheckAsk, outcome: RuleCheckOutcome, prices: PriceBook
) -> None:
    still_open = await held_open(db, check.project_id) and await _practice_active(db, check.practice_id)
    await hold_rules_lock(db, check.project_id)
    note = await db.get_one(Note, check.note_id, populate_existing=True)
    _record_outcome(check, outcome, prices)
    check.status, check.finished_at = CHECK_SKIPPED, utcnow()
    if still_open and note.status != VOIDED and note.current_analysis_id == ask.analysis_id:
        await store_check_answers(db, check, ask.inputs.rule_questions, outcome.checks)
        await evaluate_read_note(db, note, ask.text, ask.billed, ask.audit)
        check.status = CHECK_ANSWERED


async def _check_inputs(db: AsyncSession, check: AuditRuleCheck) -> CheckAsk | None:
    if not await _practice_active(db, check.practice_id) or not await held_open(db, check.project_id):
        return None
    note = await db.get_one(Note, check.note_id)
    if note.status == VOIDED or note.current_analysis_id is None:
        return None
    billed = await latest_codes(db, note.id, "billed")
    questions = await _still_to_ask(db, check, frozenset(code.code for code in billed))
    text = joined_text(current_texts(await note_texts(db, note.id)))
    if not questions or not text.strip():
        return None
    audit = await db.scalar(select(Analysis.report["audit"]).where(Analysis.id == note.current_analysis_id))
    inputs = _review_inputs(note, billed, text, questions)
    return CheckAsk(inputs, note.current_analysis_id, text, billed, audit if isinstance(audit, dict) else None)


async def _still_to_ask(db: AsyncSession, check: AuditRuleCheck, billed: frozenset[str]) -> tuple[RuleQuestion, ...]:
    answered = (await answers_for_notes(db, check.project_id, [check.note_id])).get(check.note_id, {})
    specs = await rule_specs(db, check.project_id, [rule_id for rule_id in check.rule_ids if rule_id not in answered])
    wanted = {rule_id for rule_id, spec in specs.items() if in_code_scope(spec, billed)}
    return tuple(question for question in await rule_questions(db, check.project_id) if question.id in wanted)


def _review_inputs(note: Note, billed: Sequence[Code], text: str, questions: tuple[RuleQuestion, ...]) -> ReviewInputs:
    return ReviewInputs(
        sections=frozenset(),
        setting=setting_for(note.place_code),
        place_of_service=note.place_code,
        visit_type=note.visit_type,
        service_date=note.service_date,
        billed_codes=tuple(BilledCode(code.code, code.type, code.modifiers, code.units) for code in billed),
        note_text=text,
        rule_questions=questions,
    )


def _record_outcome(check: AuditRuleCheck, outcome: RuleCheckOutcome, prices: PriceBook) -> None:
    check.answer = {"ruleChecks": [found.model_dump() for found in outcome.checks]}
    check.prompt_version, check.prompt_sha256 = outcome.prompt_version, outcome.prompt_sha256
    check.error = None
    add_check_spend(check, outcome.replies, prices)


def add_check_spend(check: AuditRuleCheck, replies: Sequence[ModelReply], prices: PriceBook) -> None:
    if not replies:
        return
    check.model = replies[-1].model
    check.input_tokens = (check.input_tokens or 0) + sum(reply.input_tokens for reply in replies)
    check.output_tokens = (check.output_tokens or 0) + sum(reply.output_tokens for reply in replies)
    costing = prices.costing(replies)
    if costing is not None:
        check.cost_microusd = (check.cost_microusd or 0) + costing.microusd
        check.price_snapshot = {**(check.price_snapshot or {}), **costing.snapshot}


async def _still_claimed(db: AsyncSession, check_id: str, claimed_at: datetime | None) -> bool:
    query = select(AuditRuleCheck.status, AuditRuleCheck.started_at).where(AuditRuleCheck.id == check_id)
    status, started_at = (await db.execute(query.with_for_update())).one()
    return status == CHECK_RUNNING and started_at == claimed_at


async def fail_check(
    db: AsyncSession, check_id: str, claimed_at: datetime | None, failure: CheckFailure, prices: PriceBook
) -> None:
    if not await _still_claimed(db, check_id, claimed_at):
        await db.rollback()
        return
    check = await db.get_one(AuditRuleCheck, check_id, populate_existing=True)
    add_check_spend(check, failure.spent, prices)
    if failure.postpone_by is not None and check.refusals + 1 < failure.most_postpones:
        _postpone(check, failure.reason, failure.postpone_by)
    else:
        _end_attempt(check, failure.reason, failure.retry_in)
    await db.commit()


def _postpone(check: AuditRuleCheck, reason: str, retry_in: timedelta) -> None:
    check.refusals, check.attempts = check.refusals + 1, max(0, check.attempts - 1)
    _end_attempt(check, reason, retry_in)


def _end_attempt(check: AuditRuleCheck, reason: str, retry_in: timedelta | None) -> None:
    check.error = reason[:CHECK_ERROR_LENGTH]
    if retry_in is None:
        check.status, check.finished_at = CHECK_FAILED, utcnow()
        return
    check.status, check.started_at, check.requested_at = CHECK_QUEUED, None, utcnow() + retry_in


async def hand_back_check(
    db: AsyncSession,
    check_id: str,
    *,
    claimed_at: datetime | None,
    spent: Sequence[ModelReply],
    prices: PriceBook,
) -> None:
    check = await db.get(AuditRuleCheck, check_id, with_for_update=True, populate_existing=True)
    if check is None or check.status != CHECK_RUNNING or check.started_at != claimed_at:
        return
    add_check_spend(check, spent, prices)
    check.status, check.started_at, check.requested_at = CHECK_QUEUED, None, utcnow()
    check.attempts = max(0, check.attempts - 1)
    await db.commit()


async def recover_stale_checks(db: AsyncSession, *, older_than: timedelta, max_attempts: int) -> int:
    stale = await db.scalars(
        select(AuditRuleCheck)
        .where(AuditRuleCheck.status == CHECK_RUNNING, AuditRuleCheck.started_at < utcnow() - older_than)
        .order_by(AuditRuleCheck.started_at, AuditRuleCheck.id)
        .with_for_update(skip_locked=True)
    )
    found = list(stale.all())
    for check in found:
        _end_attempt(check, STOPPED_WHILE_CHECKING, retry_delay(check.attempts, max_attempts))
    await db.commit()
    return len(found)
