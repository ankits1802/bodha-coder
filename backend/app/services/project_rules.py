from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.codes.project_rules import ALL_OF, RuleSpec, checked_params, rule_part_ids
from app.core.deps import Actor
from app.core.errors import Conflict, Invalid, NotFound
from app.models import utcnow
from app.models.quality import RULE_APPROVED, RULE_PROPOSED, RULE_REMOVED, AuditProject, AuditProjectRule
from app.services.audit_log import record_access
from app.services.audit_projects import open_project, project_for
from app.services.rule_checks import (
    hit_counts,
    hold_rules_lock,
    live_rules,
    project_specs,
    reevaluate_project,
    specs_of,
    unchecked_counts,
)

__all__ = [
    "NO_RULE",
    "PART_OF_COMBINED",
    "approve_rule",
    "edit_rule",
    "remove_rule",
    "rule_view",
    "rules_of_project",
]

NO_RULE = "rule not found"
REMOVED_RULE = "this rule was removed"
NOT_COMBINABLE = "a combined rule joins rules of this project that are not removed and not combined themselves"
PART_OF_COMBINED = "this rule is part of a combined rule; remove the combined rule first"
APPROVED, EDITED, REMOVED = "approved project rule", "edited project rule", "removed project rule"


async def rules_of_project(db: AsyncSession, actor: Actor, project_id: str) -> dict[str, Any]:
    project = await project_for(db, actor, project_id)
    rules = await live_rules(db, project.id)
    specs = specs_of(rules)
    hits = await hit_counts(db, project.id)
    unchecked = await unchecked_counts(db, project.id, specs)
    combined = _combinations_by_part(specs.live.values())
    views = [
        rule_view(rule, hits.get(rule.id, 0), unchecked=unchecked.get(rule.id, 0), part_of=combined.get(rule.id, []))
        for rule in rules
    ]
    return {
        "rules": views,
        "approved": sum(rule.status == RULE_APPROVED for rule in rules),
        "proposed": sum(rule.status == RULE_PROPOSED and rule.id not in combined for rule in rules),
    }


def rule_view(rule: AuditProjectRule, hits: int, *, unchecked: int = 0, part_of: Sequence[str] = ()) -> dict[str, Any]:
    return {
        "id": rule.id,
        "kind": rule.kind,
        "params": dict(rule.params),
        "source": rule.source,
        "status": rule.status,
        "hits": hits,
        "unchecked": unchecked,
        "part_of": list(part_of),
    }


async def approve_rule(db: AsyncSession, actor: Actor, project_id: str, rule_id: str) -> dict[str, Any]:
    project, rule = await _rule_for(db, actor, project_id, rule_id)
    if rule.status != RULE_APPROVED:
        if rule.kind == ALL_OF:
            await _refuse_uncombinable(db, project.id, rule.params["rule_ids"], rule.id)
        rule.status, rule.approved_by, rule.approved_at = RULE_APPROVED, actor.user.id, utcnow()
        record_access(db, actor, APPROVED, detail=f"project {project.id}: rule {rule.id}")
        await reevaluate_project(db, project.id)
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
    await reevaluate_project(db, project.id)
    await db.commit()
    return await rules_of_project(db, actor, project.id)


async def remove_rule(db: AsyncSession, actor: Actor, project_id: str, rule_id: str) -> dict[str, Any]:
    project, rule = await _rule_for(db, actor, project_id, rule_id)
    specs = await project_specs(db, project.id)
    if _combinations_by_part(specs.live.values()).get(rule.id):
        raise Conflict(PART_OF_COMBINED)
    rule.status, rule.removed_by, rule.removed_at = RULE_REMOVED, actor.user.id, utcnow()
    rule.approved_by, rule.approved_at = None, None
    record_access(db, actor, REMOVED, detail=f"project {project.id}: rule {rule.id}")
    await reevaluate_project(db, project.id)
    await db.commit()
    return await rules_of_project(db, actor, project.id)


def _combinations_by_part(rules: Iterable[RuleSpec]) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for rule in rules:
        for part in rule_part_ids(rule):
            found.setdefault(part, []).append(rule.id)
    return found


async def _rule_for(
    db: AsyncSession, actor: Actor, project_id: str, rule_id: str
) -> tuple[AuditProject, AuditProjectRule]:
    project = await open_project(db, actor, project_id)
    await hold_rules_lock(db, project.id)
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
