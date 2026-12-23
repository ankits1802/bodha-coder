from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.contracts import BilledCode, ModelReply, ReviewInputs, RuleQuestion
from app.ai.rule_questions import RuleCheckOutcome, ask_rule_checks
from app.codes.billing_codes import Code
from app.codes.places import setting_for
from app.codes.project_rules import in_code_scope
from app.core.deps import ACTIVE_PRACTICE_STATUSES
from app.core.model_prices import PriceBook
from app.models import VOIDED, Analysis, Note, Practice, utcnow
from app.models.rule_answers import (
    CHECK_ANSWERED,
    CHECK_SKIPPED,
    AuditRuleCheck,
)
from app.services.analysis import AnalysisDeps
from app.services.audit_projects import held_open
from app.services.claimed_jobs import (
    JobClaim,
    JobFailure,
    add_job_spend,
    claim_job,
    fail_job,
    hand_back_job,
    job_still_claimed,
    recover_stale_jobs,
)
from app.services.code_sets import latest_codes
from app.services.note_source import joined_text
from app.services.note_texts import current_texts, note_texts
from app.services.rule_answers import answers_for_notes, rule_questions, rule_specs, store_check_answers
from app.services.rule_checks import evaluate_read_note, hold_rules_lock
from app.services.spend_taken_back import add_spend_taken_back

__all__ = [
    "STOPPED_WHILE_CHECKING",
    "claim_check",
    "fail_check",
    "hand_back_check",
    "recover_stale_checks",
    "run_check",
]

STOPPED_WHILE_CHECKING = "worker stopped while checking"


@dataclass(frozen=True)
class CheckAsk:
    inputs: ReviewInputs
    analysis_id: str
    text: str
    billed: tuple[Code, ...]
    audit: dict[str, Any] | None


async def claim_check(db: AsyncSession) -> AuditRuleCheck | None:
    return await claim_job(db, AuditRuleCheck)


async def _practice_active(db: AsyncSession, practice_id: str) -> bool:
    return await db.scalar(select(Practice.status).where(Practice.id == practice_id)) in ACTIVE_PRACTICE_STATUSES


async def run_check(db: AsyncSession, check: AuditRuleCheck, deps: AnalysisDeps) -> None:
    claimed_at = check.started_at
    ask = await _check_inputs(db, check)
    if ask is None:
        check.status, check.finished_at = CHECK_SKIPPED, utcnow()
        await db.commit()
        return
    await db.commit()
    outcome = await ask_rule_checks(deps.client, ask.inputs)
    if not await job_still_claimed(db, AuditRuleCheck, check.id, claimed_at):
        await add_spend_taken_back(db, AuditRuleCheck, check.id, replies=outcome.replies, prices=deps.prices)
        return
    await db.refresh(check)
    await _keep_outcome(db, check, ask, outcome, deps.prices)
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
    add_job_spend(check, outcome.replies, prices)


async def fail_check(db: AsyncSession, claim: JobClaim, failure: JobFailure, prices: PriceBook) -> None:
    if await fail_job(db, AuditRuleCheck, claim, failure, prices) is not None:
        await db.commit()


async def hand_back_check(db: AsyncSession, claim: JobClaim, *, spent: Sequence[ModelReply], prices: PriceBook) -> None:
    await hand_back_job(db, AuditRuleCheck, claim, spent=spent, prices=prices)


async def recover_stale_checks(db: AsyncSession, *, older_than: timedelta, max_attempts: int) -> int:
    found = await recover_stale_jobs(
        db, AuditRuleCheck, STOPPED_WHILE_CHECKING, older_than=older_than, max_attempts=max_attempts
    )
    await db.commit()
    return len(found)
