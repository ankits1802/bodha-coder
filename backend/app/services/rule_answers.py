from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import delete, exists, func, select, true
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.audit import RuleCheck
from app.ai.contracts import RuleQuestion
from app.codes.project_rules import CUSTOM, RuleSpec, rule_part_ids
from app.core.deps import Actor
from app.models import VOIDED, Note, new_id, utcnow
from app.models.quality import RULE_APPROVED, RULE_REMOVED, AuditProjectRule
from app.models.rule_answers import CHECK_QUEUED, CHECK_RUNNING, AuditRuleAnswer, AuditRuleCheck

__all__ = [
    "ACTIVE_CHECKS",
    "NoteToCheck",
    "answers_for_notes",
    "forget_answers",
    "notes_to_check",
    "queue_rule_checks",
    "quotes_for_note",
    "reworded",
    "rule_questions",
    "store_check_answers",
    "store_read_answers",
]

ANSWER_CONSTRAINT = "uq_audit_rule_answers_rule_note"
ACTIVE_CHECKS = (CHECK_QUEUED, CHECK_RUNNING)
QUESTION = "question"
ROWS_PER_INSERT = 1000


@dataclass
class NoteToCheck:
    practice_id: str
    rule_ids: list[str] = field(default_factory=list)


async def rule_questions(db: AsyncSession, project_id: str | None) -> tuple[RuleQuestion, ...]:
    if project_id is None:
        return ()
    rules = await db.scalars(
        select(AuditProjectRule)
        .where(AuditProjectRule.project_id == project_id, AuditProjectRule.status != RULE_REMOVED)
        .order_by(AuditProjectRule.created_at, AuditProjectRule.id)
    )
    return _questions_of(list(rules.all()))


def _questions_of(rules: Sequence[AuditProjectRule]) -> tuple[RuleQuestion, ...]:
    approved = [RuleSpec(rule.id, rule.kind, dict(rule.params)) for rule in rules if rule.status == RULE_APPROVED]
    asked = {spec.id for spec in approved} | {part for spec in approved for part in rule_part_ids(spec)}
    return tuple(
        RuleQuestion(rule.id, str(rule.params[QUESTION])) for rule in rules if rule.kind == CUSTOM and rule.id in asked
    )


async def answers_for_notes(db: AsyncSession, project_id: str, note_ids: Sequence[str]) -> dict[str, dict[str, str]]:
    if not note_ids:
        return {}
    rows = await db.execute(
        select(AuditRuleAnswer.note_id, AuditRuleAnswer.rule_id, AuditRuleAnswer.result).where(
            AuditRuleAnswer.project_id == project_id, AuditRuleAnswer.note_id.in_(list(note_ids))
        )
    )
    found: dict[str, dict[str, str]] = {}
    for note_id, rule_id, result in rows.tuples():
        found.setdefault(note_id, {})[rule_id] = result
    return found


async def quotes_for_note(db: AsyncSession, note_id: str) -> dict[str, str | None]:
    rows = await db.execute(
        select(AuditRuleAnswer.rule_id, AuditRuleAnswer.quote).where(AuditRuleAnswer.note_id == note_id)
    )
    return {rule_id: quote or None for rule_id, quote in rows.tuples()}


async def store_read_answers(
    db: AsyncSession, note: Note, analysis_id: str, asked: Sequence[RuleQuestion], checks: Sequence[RuleCheck]
) -> None:
    if note.project_id is None or not asked:
        return
    asked_ids = [question.id for question in asked]
    await db.execute(
        delete(AuditRuleAnswer).where(AuditRuleAnswer.note_id == note.id, AuditRuleAnswer.rule_id.in_(asked_ids))
    )
    kept = await _still_worded(db, note.project_id, asked, checks)
    if kept:
        rows = _answer_rows(note.practice_id, note.project_id, note.id, kept, analysis_id=analysis_id)
        await db.execute(insert(AuditRuleAnswer).values(rows))


async def store_check_answers(
    db: AsyncSession, check: AuditRuleCheck, asked: Sequence[RuleQuestion], checks: Sequence[RuleCheck]
) -> None:
    kept = await _still_worded(db, check.project_id, asked, checks)
    if kept:
        rows = _answer_rows(check.practice_id, check.project_id, check.note_id, kept, check_id=check.id)
        await db.execute(insert(AuditRuleAnswer).values(rows).on_conflict_do_nothing(constraint=ANSWER_CONSTRAINT))


def reworded(before: Mapping[str, Any], after: Mapping[str, Any]) -> bool:
    return before.get(QUESTION) != after.get(QUESTION)


async def forget_answers(db: AsyncSession, rule_id: str) -> None:
    await db.execute(delete(AuditRuleAnswer).where(AuditRuleAnswer.rule_id == rule_id))


async def _still_worded(
    db: AsyncSession, project_id: str, asked: Sequence[RuleQuestion], checks: Sequence[RuleCheck]
) -> list[RuleCheck]:
    if not checks:
        return []
    current = set(await rule_questions(db, project_id))
    worded = {question.id for question in asked if question in current}
    return [check for check in checks if check.ruleId in worded]


def _answer_rows(
    practice_id: str,
    project_id: str,
    note_id: str,
    checks: Sequence[RuleCheck],
    *,
    analysis_id: str | None = None,
    check_id: str | None = None,
) -> list[dict[str, Any]]:
    now = utcnow()
    source = {"analysis_id": analysis_id, "check_id": check_id}
    place = {"practice_id": practice_id, "project_id": project_id, "note_id": note_id}
    return [
        {
            "id": new_id(),
            "created_at": now,
            "answered_at": now,
            "rule_id": check.ruleId,
            "result": check.answer,
            "quote": check.quote or None,
            **place,
            **source,
        }
        for check in checks
    ]


async def notes_to_check(db: AsyncSession, project_id: str, rule_ids: Collection[str]) -> dict[str, NoteToCheck]:
    if not rule_ids:
        return {}
    rules = (
        select(AuditProjectRule.id.label("rule_id"))
        .where(AuditProjectRule.project_id == project_id, AuditProjectRule.id.in_(list(rule_ids)))
        .subquery()
    )
    answered = exists().where(AuditRuleAnswer.note_id == Note.id, AuditRuleAnswer.rule_id == rules.c.rule_id)
    asked = exists().where(
        AuditRuleCheck.note_id == Note.id,
        AuditRuleCheck.status.in_(ACTIVE_CHECKS),
        AuditRuleCheck.rule_ids.contains(func.jsonb_build_array(rules.c.rule_id)),
    )
    rows = await db.execute(
        select(Note.id, Note.practice_id, rules.c.rule_id)
        .join(rules, true())
        .where(
            Note.project_id == project_id,
            Note.status != VOIDED,
            Note.current_analysis_id.is_not(None),
            ~answered,
            ~asked,
        )
        .order_by(Note.id, rules.c.rule_id)
    )
    found: dict[str, NoteToCheck] = {}
    for note_id, practice_id, rule_id in rows.tuples():
        found.setdefault(note_id, NoteToCheck(practice_id)).rule_ids.append(rule_id)
    return found


async def queue_rule_checks(db: AsyncSession, actor: Actor, project_id: str, rule_ids: Collection[str]) -> int:
    asked = {question.id for question in await rule_questions(db, project_id)}
    pending = await notes_to_check(db, project_id, [rule_id for rule_id in rule_ids if rule_id in asked])
    run_id, now = new_id(), utcnow()
    rows = [
        {
            "id": new_id(),
            "created_at": now,
            "practice_id": note.practice_id,
            "project_id": project_id,
            "note_id": note_id,
            "run_id": run_id,
            "rule_ids": note.rule_ids,
            "requested_by": actor.user.id,
            "status": CHECK_QUEUED,
            "requested_at": now,
            "attempts": 0,
            "refusals": 0,
        }
        for note_id, note in pending.items()
    ]
    for start in range(0, len(rows), ROWS_PER_INSERT):
        await db.execute(insert(AuditRuleCheck).values(rows[start : start + ROWS_PER_INSERT]))
    return len(rows)
