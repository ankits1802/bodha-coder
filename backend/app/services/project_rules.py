from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.codes.project_rules import ALL_OF
from app.core.deps import Actor
from app.core.errors import Conflict, NotFound
from app.models import utcnow
from app.models.quality import (
    RULE_APPROVED,
    RULE_EXCLUDED,
    RULE_PROPOSED,
    RULE_REMOVED,
    AuditProject,
    AuditProjectRule,
)
from app.services import rule_lifecycle
from app.services.audit_log import record_access
from app.services.audit_projects import open_project, project_for
from app.services.rule_checks import (
    hit_counts,
    hold_rules_lock,
    live_rules,
    reevaluate_project,
    specs_of,
    unchecked_counts,
)
from app.services.rule_jobs import rules_pending
from app.services.rule_lifecycle import PART_OF_COMBINED, REMOVED_RULE, combinations_by_part, rule_view

__all__ = [
    "NOT_A_COPY",
    "NOT_IN_FORCE",
    "NO_RULE",
    "PART_OF_CHECKED",
    "PART_OF_COMBINED",
    "PARTS_UNCHECKED",
    "PRACTICE_COPY",
    "approve_rule",
    "edit_rule",
    "exclude_rule",
    "include_rule",
    "remove_rule",
    "rules_of_project",
]

NO_RULE = "rule not found"
PRACTICE_COPY = "this rule comes from the practice's rules; change it in Setup, or uncheck it for this audit"
NOT_A_COPY = "only a practice rule can be checked or unchecked for one audit"
NOT_IN_FORCE = "this practice rule is not approved; approve it in Setup first"
PART_OF_CHECKED = "this rule is part of a checked combined rule; uncheck the combined rule first"
PARTS_UNCHECKED = "this combined rule joins unchecked rules; check them first"
APPROVED, EDITED, REMOVED = "approved project rule", "edited project rule", "removed project rule"
INCLUDED, EXCLUDED = "checked practice rule in project", "unchecked practice rule in project"


async def rules_of_project(db: AsyncSession, actor: Actor, project_id: str) -> dict[str, Any]:
    project = await project_for(db, actor, project_id)
    rules = await live_rules(db, project.id)
    specs = specs_of(rules)
    hits = await hit_counts(db, project.id)
    unchecked = await unchecked_counts(db, project.id, specs)
    combined = combinations_by_part(specs.live.values())
    views = [
        rule_view(
            rule,
            hits.get(rule.id, 0),
            unchecked=unchecked.get(rule.id, 0),
            part_of=combined.get(rule.id, []),
            practice_rule_id=rule.practice_rule_id,
        )
        for rule in rules
    ]
    return {
        "rules": views,
        "approved": sum(rule.status == RULE_APPROVED for rule in rules),
        "proposed": sum(_to_approve(rule, combined) for rule in rules),
        "pending": await rules_pending(db, project.id),
    }


async def approve_rule(db: AsyncSession, actor: Actor, project_id: str, rule_id: str) -> dict[str, Any]:
    project, rule, siblings = await _own_rule_for(db, actor, project_id, rule_id)
    if rule_lifecycle.approve(rule, siblings, actor):
        await _changed(db, actor, project, rule, APPROVED)
    await db.commit()
    return await rules_of_project(db, actor, project.id)


async def edit_rule(
    db: AsyncSession, actor: Actor, project_id: str, rule_id: str, params: Mapping[str, Any]
) -> dict[str, Any]:
    project, rule, siblings = await _own_rule_for(db, actor, project_id, rule_id)
    rule_lifecycle.edit(rule, params, siblings, actor)
    await _changed(db, actor, project, rule, EDITED)
    await db.commit()
    return await rules_of_project(db, actor, project.id)


async def remove_rule(db: AsyncSession, actor: Actor, project_id: str, rule_id: str) -> dict[str, Any]:
    project, rule, siblings = await _own_rule_for(db, actor, project_id, rule_id)
    rule_lifecycle.remove(rule, siblings, actor)
    await _changed(db, actor, project, rule, REMOVED)
    await db.commit()
    return await rules_of_project(db, actor, project.id)


async def exclude_rule(db: AsyncSession, actor: Actor, project_id: str, rule_id: str) -> dict[str, Any]:
    project, rule = await _copy_for(db, actor, project_id, rule_id)
    if rule.status == RULE_APPROVED:
        if combinations_by_part(specs_of(await live_rules(db, project.id)).approved).get(rule.id):
            raise Conflict(PART_OF_CHECKED)
        rule.status, rule.approved_by, rule.approved_at = RULE_EXCLUDED, None, None
        rule.excluded_by, rule.excluded_at = actor.user.id, utcnow()
        await _changed(db, actor, project, rule, EXCLUDED)
    await db.commit()
    return await rules_of_project(db, actor, project.id)


async def include_rule(db: AsyncSession, actor: Actor, project_id: str, rule_id: str) -> dict[str, Any]:
    project, rule = await _copy_for(db, actor, project_id, rule_id)
    if rule.status == RULE_EXCLUDED:
        if _joins_excluded(rule, await live_rules(db, project.id)):
            raise Conflict(PARTS_UNCHECKED)
        rule.status, rule.approved_by, rule.approved_at = RULE_APPROVED, actor.user.id, utcnow()
        rule.excluded_by, rule.excluded_at = None, None
        await _changed(db, actor, project, rule, INCLUDED)
    await db.commit()
    return await rules_of_project(db, actor, project.id)


def _to_approve(rule: AuditProjectRule, combined: Mapping[str, Sequence[str]]) -> bool:
    return rule.status == RULE_PROPOSED and rule.practice_rule_id is None and rule.id not in combined


def _joins_excluded(rule: AuditProjectRule, rules: Sequence[AuditProjectRule]) -> bool:
    parts = set(rule.params.get("rule_ids", [])) if rule.kind == ALL_OF else set()
    return any(each.id in parts and each.status == RULE_EXCLUDED for each in rules)


async def _changed(db: AsyncSession, actor: Actor, project: AuditProject, rule: AuditProjectRule, action: str) -> None:
    record_access(db, actor, action, detail=f"project {project.id}: rule {rule.id}")
    await reevaluate_project(db, project.id)


async def _own_rule_for(
    db: AsyncSession, actor: Actor, project_id: str, rule_id: str
) -> tuple[AuditProject, AuditProjectRule, dict[str, AuditProjectRule]]:
    project, rule = await _rule_for(db, actor, project_id, rule_id)
    if rule.practice_rule_id is not None:
        raise Conflict(PRACTICE_COPY)
    siblings = {each.id: each for each in await live_rules(db, project.id) if each.practice_rule_id is None}
    return project, rule, siblings


async def _copy_for(
    db: AsyncSession, actor: Actor, project_id: str, rule_id: str
) -> tuple[AuditProject, AuditProjectRule]:
    project, rule = await _rule_for(db, actor, project_id, rule_id)
    if rule.practice_rule_id is None:
        raise Conflict(NOT_A_COPY)
    if rule.status not in (RULE_APPROVED, RULE_EXCLUDED):
        raise Conflict(NOT_IN_FORCE)
    return project, rule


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
