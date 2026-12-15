from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.codes.billing_codes import Code
from app.codes.documentation import measure_documentation
from app.codes.project_rules import (
    BILLED_CODE_IN,
    EXAM_SYSTEMS_BELOW,
    EXAM_VITALS_ONLY,
    REQUIRED_ELEMENT_ABSENT,
    ROS_MINIMAL,
    NoteFacts,
    RuleSpec,
    element_check,
    hit_rule_ids,
    rule_part_ids,
    unchecked_rule_ids,
)
from app.core.db import hold_transaction_lock
from app.models import VOIDED, Analysis, Note, NoteText, new_id, utcnow
from app.models.quality import RULE_APPROVED, RULE_REMOVED, AuditProjectRule, AuditRuleHit
from app.services.code_sets import latest_codes_for
from app.services.note_texts import current_texts

__all__ = [
    "ProjectSpecs",
    "evaluate_read_note",
    "hit_counts",
    "hold_rules_lock",
    "live_rules",
    "note_facts",
    "project_specs",
    "reevaluate_project",
    "specs_of",
    "unchecked_counts",
]

RULES_LOCK = "project-rules:"
HIT_ROWS_PER_INSERT = 1000
HIT_CONSTRAINT = "uq_audit_rule_hits_rule_note"
DOCUMENTATION_KINDS = frozenset({ROS_MINIMAL, EXAM_SYSTEMS_BELOW, EXAM_VITALS_ONLY})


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


def note_facts(text: str | None, billed: Sequence[Code], audit: Mapping[str, Any] | None) -> NoteFacts:
    documentation = measure_documentation(text) if text and text.strip() else None
    required = (audit or {}).get("requiredElements") or []
    return NoteFacts(documentation, frozenset(code.code for code in billed), element_check(required))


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
        hits = hit_rule_ids(specs.approved, note_facts(text, billed, audit), specs.live)
        await _insert_hits(db, note.project_id, [(note.id, note.practice_id, rule_id) for rule_id in hits])


async def reevaluate_project(db: AsyncSession, project_id: str) -> None:
    await db.flush()
    await hold_rules_lock(db, project_id)
    specs = await project_specs(db, project_id)
    await db.execute(delete(AuditRuleHit).where(AuditRuleHit.project_id == project_id))
    if not specs.approved:
        return
    kinds = specs.kinds_read()
    notes = await _read_notes(db, project_id)
    texts = await _current_texts(db, project_id) if kinds & DOCUMENTATION_KINDS else {}
    billed = await latest_codes_for(db, "billed", [note.id for note in notes]) if BILLED_CODE_IN in kinds else {}
    rows = []
    for note in notes:
        facts = note_facts(texts.get(note.id), billed.get(note.id, ()), {"requiredElements": note.required})
        rows.extend((note.id, note.practice_id, rule_id) for rule_id in hit_rule_ids(specs.approved, facts, specs.live))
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
    if not any(rule.kind == REQUIRED_ELEMENT_ABSENT for rule in rules):
        return {}
    counts: dict[str, int] = defaultdict(int)
    for note in await _read_notes(db, project_id):
        for rule_id in unchecked_rule_ids(rules, element_check(note.required), specs.live):
            counts[rule_id] += 1
    return dict(counts)


async def _read_notes(db: AsyncSession, project_id: str) -> list[ReadNote]:
    required = Analysis.report["audit"]["requiredElements"]
    rows = await db.execute(
        select(Note.id, Note.practice_id, required)
        .join(Analysis, Analysis.id == Note.current_analysis_id)
        .where(Note.project_id == project_id, Note.status != VOIDED)
        .order_by(Note.service_date, Note.id)
    )
    return [
        ReadNote(note_id, practice_id, found if isinstance(found, list) else [])
        for note_id, practice_id, found in rows.tuples()
    ]


async def _current_texts(db: AsyncSession, project_id: str) -> dict[str, str]:
    read = select(Note.id).where(
        Note.project_id == project_id, Note.status != VOIDED, Note.current_analysis_id.is_not(None)
    )
    rows = await db.scalars(
        select(NoteText).where(NoteText.note_id.in_(read)).order_by(NoteText.note_id, NoteText.revision)
    )
    by_note: dict[str, list[NoteText]] = defaultdict(list)
    for text in rows.all():
        by_note[text.note_id].append(text)
    joined = {note_id: "\n\n".join(item.text for item in current_texts(texts)) for note_id, texts in by_note.items()}
    return {note_id: text for note_id, text in joined.items() if text}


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
