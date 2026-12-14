from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.codes.billing_codes import Code
from app.codes.documentation import measure_documentation
from app.codes.project_rules import ALL_OF, NoteFacts, RuleSpec, absent_elements, checked_params, hit_rule_ids
from app.core.deps import Actor
from app.core.errors import Conflict, Invalid, NotFound
from app.models import VOIDED, Analysis, Note, utcnow
from app.models.quality import (
    RULE_APPROVED,
    RULE_PROPOSED,
    RULE_REMOVED,
    AuditProject,
    AuditProjectRule,
    AuditRuleHit,
)
from app.services.audit_log import record_access
from app.services.audit_projects import project_for
from app.services.code_sets import latest_codes
from app.services.note_texts import current_texts, note_texts

__all__ = [
    "NO_RULE",
    "approve_rule",
    "edit_rule",
    "evaluate_read_note",
    "note_facts",
    "remove_rule",
    "rule_view",
    "rules_of_project",
]

NO_RULE = "rule not found"
REMOVED_RULE = "this rule was removed"
NOT_COMBINABLE = "a combined rule joins rules of this project that are not removed and not combined themselves"
APPROVED, EDITED, REMOVED = "approved project rule", "edited project rule", "removed project rule"


async def rules_of_project(db: AsyncSession, actor: Actor, project_id: str) -> dict[str, Any]:
    project = await project_for(db, actor, project_id)
    rules = await _live_rules(db, project.id)
    hits = await _hit_counts(db, project.id)
    views = [rule_view(rule, hits.get(rule.id, 0)) for rule in rules]
    return {
        "rules": views,
        "approved": sum(rule.status == RULE_APPROVED for rule in rules),
        "proposed": sum(rule.status == RULE_PROPOSED for rule in rules),
    }


def rule_view(rule: AuditProjectRule, hits: int) -> dict[str, Any]:
    return {
        "id": rule.id,
        "kind": rule.kind,
        "params": dict(rule.params),
        "source": rule.source,
        "status": rule.status,
        "hits": hits,
    }


async def approve_rule(db: AsyncSession, actor: Actor, project_id: str, rule_id: str) -> dict[str, Any]:
    project, rule = await _rule_for(db, actor, project_id, rule_id)
    if rule.status != RULE_APPROVED:
        rule.status, rule.approved_by, rule.approved_at = RULE_APPROVED, actor.user.id, utcnow()
        record_access(db, actor, APPROVED, detail=f"project {project.id}: rule {rule.id}")
        await reevaluate_project(db, project)
    await db.commit()
    return await rules_of_project(db, actor, project.id)


async def edit_rule(
    db: AsyncSession, actor: Actor, project_id: str, rule_id: str, params: Mapping[str, Any]
) -> dict[str, Any]:
    project, rule = await _rule_for(db, actor, project_id, rule_id)
    try:
        checked = checked_params(rule.kind, params)
    except ValueError as error:
        raise Invalid(str(error)) from error
    if rule.kind == ALL_OF:
        await _refuse_uncombinable(db, project.id, checked["rule_ids"], rule.id)
    rule.params, rule.edited_by, rule.edited_at = checked, actor.user.id, utcnow()
    rule.status, rule.approved_by, rule.approved_at = RULE_PROPOSED, None, None
    record_access(db, actor, EDITED, detail=f"project {project.id}: rule {rule.id}")
    await reevaluate_project(db, project)
    await db.commit()
    return await rules_of_project(db, actor, project.id)


async def remove_rule(db: AsyncSession, actor: Actor, project_id: str, rule_id: str) -> dict[str, Any]:
    project, rule = await _rule_for(db, actor, project_id, rule_id)
    rule.status, rule.removed_by, rule.removed_at = RULE_REMOVED, actor.user.id, utcnow()
    rule.approved_by, rule.approved_at = None, None
    record_access(db, actor, REMOVED, detail=f"project {project.id}: rule {rule.id}")
    await reevaluate_project(db, project)
    await db.commit()
    return await rules_of_project(db, actor, project.id)


def note_facts(text: str | None, billed: Sequence[Code], audit: Mapping[str, Any] | None) -> NoteFacts:
    documentation = measure_documentation(text) if text and text.strip() else None
    required = (audit or {}).get("requiredElements") or []
    return NoteFacts(documentation, frozenset(code.code for code in billed), absent_elements(required))


async def evaluate_read_note(
    db: AsyncSession, note: Note, text: str | None, billed: Sequence[Code], audit: Mapping[str, Any] | None
) -> None:
    if note.project_id is None:
        return
    rules = await _approved_specs(db, note.project_id)
    facts = note_facts(text, billed, audit) if rules else None
    await _replace_hits(db, note, hit_rule_ids(list(rules.values()), facts, rules) if facts else [])


async def reevaluate_project(db: AsyncSession, project: AuditProject) -> None:
    await db.flush()
    rules = await _approved_specs(db, project.id)
    await db.execute(delete(AuditRuleHit).where(AuditRuleHit.project_id == project.id))
    if not rules:
        return
    for note, report in await _read_notes(db, project.id):
        facts = await _stored_facts(db, note, report)
        await _replace_hits(db, note, hit_rule_ids(list(rules.values()), facts, rules))


async def _stored_facts(db: AsyncSession, note: Note, report: Mapping[str, Any] | None) -> NoteFacts:
    texts = current_texts(await note_texts(db, note.id))
    text = "\n\n".join(item.text for item in texts) or None
    billed = await latest_codes(db, note.id, "billed")
    return note_facts(text, billed, (report or {}).get("audit"))


async def _read_notes(db: AsyncSession, project_id: str) -> list[tuple[Note, dict[str, Any] | None]]:
    rows = await db.execute(
        select(Note, Analysis.report)
        .join(Analysis, Analysis.id == Note.current_analysis_id)
        .where(Note.project_id == project_id, Note.status != VOIDED)
        .order_by(Note.service_date, Note.id)
    )
    return list(rows.tuples().all())


async def _replace_hits(db: AsyncSession, note: Note, rule_ids: Sequence[str]) -> None:
    await db.execute(delete(AuditRuleHit).where(AuditRuleHit.note_id == note.id))
    for rule_id in rule_ids:
        db.add(AuditRuleHit(practice_id=note.practice_id, project_id=note.project_id, rule_id=rule_id, note_id=note.id))
    await db.flush()


async def _approved_specs(db: AsyncSession, project_id: str) -> dict[str, RuleSpec]:
    rules = await db.scalars(
        select(AuditProjectRule).where(
            AuditProjectRule.project_id == project_id, AuditProjectRule.status == RULE_APPROVED
        )
    )
    return {rule.id: RuleSpec(rule.id, rule.kind, dict(rule.params)) for rule in rules.all()}


async def _live_rules(db: AsyncSession, project_id: str) -> list[AuditProjectRule]:
    rules = await db.scalars(
        select(AuditProjectRule)
        .where(AuditProjectRule.project_id == project_id, AuditProjectRule.status != RULE_REMOVED)
        .order_by(AuditProjectRule.created_at, AuditProjectRule.id)
    )
    return list(rules.all())


async def _hit_counts(db: AsyncSession, project_id: str) -> dict[str, int]:
    rows = await db.execute(
        select(AuditRuleHit.rule_id, func.count(AuditRuleHit.id))
        .where(AuditRuleHit.project_id == project_id)
        .group_by(AuditRuleHit.rule_id)
    )
    return {rule_id: count for rule_id, count in rows.tuples()}


async def _rule_for(
    db: AsyncSession, actor: Actor, project_id: str, rule_id: str
) -> tuple[AuditProject, AuditProjectRule]:
    project = await project_for(db, actor, project_id)
    rule = await db.get(AuditProjectRule, rule_id, with_for_update=True)
    if rule is None or rule.project_id != project.id:
        raise NotFound(NO_RULE)
    if rule.status == RULE_REMOVED:
        raise Conflict(REMOVED_RULE)
    return project, rule


async def _refuse_uncombinable(db: AsyncSession, project_id: str, rule_ids: Sequence[str], own_id: str) -> None:
    found = await db.scalars(
        select(AuditProjectRule).where(AuditProjectRule.id.in_(rule_ids), AuditProjectRule.project_id == project_id)
    )
    usable = [rule for rule in found.all() if rule.status != RULE_REMOVED and rule.kind != ALL_OF]
    if own_id in rule_ids or len(usable) != len(set(rule_ids)):
        raise Invalid(NOT_COMBINABLE)
