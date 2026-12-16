from __future__ import annotations

from collections import defaultdict
from collections.abc import AsyncIterator, Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Select, delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.codes.billing_codes import Code
from app.codes.project_rules import (
    BILLED_CODE_IN,
    CUSTOM,
    NoteFacts,
    RuleSpec,
    element_check,
    hit_rule_ids,
    rule_part_ids,
    unchecked_rule_ids,
)
from app.core.db import hold_transaction_lock
from app.models import VOIDED, Analysis, Note, new_id, utcnow
from app.models.quality import RULE_APPROVED, RULE_REMOVED, AuditProjectRule, AuditRuleHit
from app.services.code_sets import latest_codes_for
from app.services.rule_answers import answers_for_notes

__all__ = [
    "NOTES_PER_PAGE",
    "ProjectSpecs",
    "evaluate_read_note",
    "hit_counts",
    "hold_rules_lock",
    "live_rules",
    "note_facts",
    "note_hit_ids",
    "project_specs",
    "read_note_facts",
    "reevaluate_project",
    "specs_of",
    "unchecked_counts",
]

RULES_LOCK = "project-rules:"
HIT_ROWS_PER_INSERT = 1000
NOTES_PER_PAGE = 500
HIT_CONSTRAINT = "uq_audit_rule_hits_rule_note"
BILLED_KINDS = frozenset({BILLED_CODE_IN, CUSTOM})


@dataclass(frozen=True)
class ProjectSpecs:
    approved: list[RuleSpec]
    live: dict[str, RuleSpec]

    def kinds_read(self) -> frozenset[str]:
        parts = [self.live.get(part) for rule in self.approved for part in rule_part_ids(rule)]
        return frozenset(rule.kind for rule in [*self.approved, *parts] if rule is not None)


@dataclass(frozen=True)
class ReadNote:
    id: str
    practice_id: str
    required: Sequence[Any]


async def hold_rules_lock(db: AsyncSession, project_id: str) -> None:
    await hold_transaction_lock(db, RULES_LOCK + project_id)


def note_facts(billed: Sequence[Code], audit: Mapping[str, Any] | None, answers: Mapping[str, str]) -> NoteFacts:
    required = (audit or {}).get("requiredElements") or []
    return NoteFacts(frozenset(code.code for code in billed), element_check(required), dict(answers))


async def live_rules(db: AsyncSession, project_id: str) -> list[AuditProjectRule]:
    rules = await db.scalars(
        select(AuditProjectRule)
        .where(AuditProjectRule.project_id == project_id, AuditProjectRule.status != RULE_REMOVED)
        .order_by(AuditProjectRule.created_at, AuditProjectRule.id)
    )
    return list(rules.all())


def specs_of(rules: Sequence[AuditProjectRule]) -> ProjectSpecs:
    live = {rule.id: RuleSpec(rule.id, rule.kind, dict(rule.params)) for rule in rules}
    return ProjectSpecs([live[rule.id] for rule in rules if rule.status == RULE_APPROVED], live)


async def project_specs(db: AsyncSession, project_id: str) -> ProjectSpecs:
    return specs_of(await live_rules(db, project_id))


async def evaluate_read_note(
    db: AsyncSession, note: Note, text: str | None, billed: Sequence[Code], audit: Mapping[str, Any] | None
) -> None:
    if note.project_id is None:
        return
    await hold_rules_lock(db, note.project_id)
    specs = await project_specs(db, note.project_id)
    await db.execute(delete(AuditRuleHit).where(AuditRuleHit.note_id == note.id))
    if specs.approved:
        answers = await _answers(db, note.project_id, [note.id], specs.kinds_read())
        facts = note_facts(billed, audit, answers.get(note.id, {}))
        hits = hit_rule_ids(specs.approved, facts, specs.live)
        await _insert_hits(db, note.project_id, [(note.id, note.practice_id, rule_id) for rule_id in hits])


async def reevaluate_project(db: AsyncSession, project_id: str) -> None:
    await db.flush()
    await hold_rules_lock(db, project_id)
    specs = await project_specs(db, project_id)
    await db.execute(delete(AuditRuleHit).where(AuditRuleHit.project_id == project_id))
    if not specs.approved:
        return
    kinds = specs.kinds_read()
    async for notes in _read_note_pages(db, project_id):
        facts = await _facts_of(db, project_id, notes, kinds)
        rows = [
            (note.id, note.practice_id, rule_id)
            for note in notes
            for rule_id in hit_rule_ids(specs.approved, facts[note.id], specs.live)
        ]
        await _insert_hits(db, project_id, rows)


async def hit_counts(db: AsyncSession, project_id: str) -> dict[str, int]:
    rows = await db.execute(
        select(AuditRuleHit.rule_id, func.count(AuditRuleHit.id))
        .join(Note, Note.id == AuditRuleHit.note_id)
        .where(AuditRuleHit.project_id == project_id, Note.status != VOIDED)
        .group_by(AuditRuleHit.rule_id)
    )
    return {rule_id: count for rule_id, count in rows.tuples()}


async def unchecked_counts(db: AsyncSession, project_id: str, specs: ProjectSpecs) -> dict[str, int]:
    rules = list(specs.live.values())
    kinds = frozenset(rule.kind for rule in rules)
    if not kinds - {BILLED_CODE_IN}:
        return {}
    counts: dict[str, int] = defaultdict(int)
    async for notes in _read_note_pages(db, project_id):
        facts = await _facts_of(db, project_id, notes, kinds)
        flagged = await _hits_by_note(db, [note.id for note in notes])
        for note in notes:
            for rule_id in set(unchecked_rule_ids(rules, facts[note.id], specs.live)) - flagged[note.id]:
                counts[rule_id] += 1
    return dict(counts)


async def _hits_by_note(db: AsyncSession, note_ids: Sequence[str]) -> defaultdict[str, set[str]]:
    query = select(AuditRuleHit.note_id, AuditRuleHit.rule_id).where(AuditRuleHit.note_id.in_(note_ids))
    rows = await db.execute(query)
    found: defaultdict[str, set[str]] = defaultdict(set)
    for note_id, rule_id in rows.tuples():
        found[note_id].add(rule_id)
    return found


async def read_note_facts(db: AsyncSession, note: Note, kinds: Collection[str]) -> NoteFacts | None:
    if note.project_id is None:
        return None
    notes = await _read_notes(db, _read_notes_query(note.project_id).where(Note.id == note.id))
    if not notes:
        return None
    return (await _facts_of(db, note.project_id, notes, kinds))[note.id]


async def note_hit_ids(db: AsyncSession, note_id: str) -> frozenset[str]:
    found = await db.scalars(select(AuditRuleHit.rule_id).where(AuditRuleHit.note_id == note_id))
    return frozenset(found.all())


async def _read_note_pages(db: AsyncSession, project_id: str) -> AsyncIterator[list[ReadNote]]:
    after = ""
    while True:
        query = _read_notes_query(project_id).where(Note.id > after).order_by(Note.id).limit(NOTES_PER_PAGE)
        page = await _read_notes(db, query)
        if page:
            yield page
        if len(page) < NOTES_PER_PAGE:
            return
        after = page[-1].id


def _read_notes_query(project_id: str) -> Select[Any]:
    required = Analysis.report["audit"]["requiredElements"]
    return (
        select(Note.id, Note.practice_id, required)
        .join(Analysis, Analysis.id == Note.current_analysis_id)
        .where(Note.project_id == project_id, Note.status != VOIDED)
    )


async def _read_notes(db: AsyncSession, query: Select[Any]) -> list[ReadNote]:
    rows = await db.execute(query)
    return [
        ReadNote(note_id, practice_id, found if isinstance(found, list) else [])
        for note_id, practice_id, found in rows.tuples()
    ]


async def _facts_of(
    db: AsyncSession, project_id: str, notes: Sequence[ReadNote], kinds: Collection[str]
) -> dict[str, NoteFacts]:
    ids = [note.id for note in notes]
    billed = await latest_codes_for(db, "billed", ids) if BILLED_KINDS & set(kinds) else {}
    answers = await _answers(db, project_id, ids, kinds)
    return {
        note.id: note_facts(billed.get(note.id, ()), {"requiredElements": note.required}, answers.get(note.id, {}))
        for note in notes
    }


async def _answers(
    db: AsyncSession, project_id: str, note_ids: Sequence[str], kinds: Collection[str]
) -> dict[str, dict[str, str]]:
    if CUSTOM not in kinds or not note_ids:
        return {}
    return await answers_for_notes(db, project_id, note_ids)


async def _insert_hits(db: AsyncSession, project_id: str, hits: Sequence[tuple[str, str, str]]) -> None:
    now = utcnow()
    rows = [
        {
            "id": new_id(),
            "created_at": now,
            "practice_id": practice_id,
            "project_id": project_id,
            "rule_id": rule_id,
            "note_id": note_id,
        }
        for note_id, practice_id, rule_id in hits
    ]
    for start in range(0, len(rows), HIT_ROWS_PER_INSERT):
        chunk = rows[start : start + HIT_ROWS_PER_INSERT]
        await db.execute(insert(AuditRuleHit).values(chunk).on_conflict_do_nothing(constraint=HIT_CONSTRAINT))
