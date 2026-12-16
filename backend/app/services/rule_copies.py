from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import hold_transaction_lock
from app.models import new_id
from app.models.quality import (
    AUDIT_OPEN,
    RULE_APPROVED,
    RULE_EXCLUDED,
    RULE_PROPOSED,
    RULE_REMOVED,
    AuditPracticeRule,
    AuditProject,
    AuditProjectRule,
)
from app.services.rule_answers import forget_answers, reworded
from app.services.rule_checks import hold_rules_lock

__all__ = [
    "CopyChanges",
    "copy_into_project",
    "hold_practice_rules_lock",
    "practice_rules_of",
    "sync_open_projects",
]

PRACTICE_RULES_LOCK = "practice-rules:"
Copies = dict[str, AuditProjectRule]


@dataclass
class CopyChanges:
    changed: bool = False
    in_force: list[str] = field(default_factory=list)
    reworded: list[str] = field(default_factory=list)


async def hold_practice_rules_lock(db: AsyncSession, practice_id: str) -> None:
    await hold_transaction_lock(db, PRACTICE_RULES_LOCK + practice_id)


async def practice_rules_of(
    db: AsyncSession, practice_id: str, *, also: Iterable[str] = ()
) -> dict[str, AuditPracticeRule]:
    wanted = or_(AuditPracticeRule.status != RULE_REMOVED, AuditPracticeRule.id.in_(list(also)))
    rows = await db.scalars(
        select(AuditPracticeRule)
        .where(AuditPracticeRule.practice_id == practice_id, wanted)
        .order_by(AuditPracticeRule.created_at, AuditPracticeRule.id)
    )
    return {rule.id: rule for rule in rows.all()}


@dataclass
class _Target:
    db: AsyncSession
    project: AuditProject
    copies: Copies
    actor_id: str
    changes: CopyChanges = field(default_factory=CopyChanges)


async def copy_into_project(db: AsyncSession, project: AuditProject, actor_id: str) -> CopyChanges:
    await hold_practice_rules_lock(db, project.practice_id)
    rules = await practice_rules_of(db, project.practice_id)
    return await _sync(_Target(db, project, {}, actor_id), rules, list(rules))


async def sync_open_projects(
    db: AsyncSession, practice_id: str, rule_ids: list[str], actor_id: str
) -> dict[str, CopyChanges]:
    rules = await practice_rules_of(db, practice_id, also=rule_ids)
    changed = {}
    for project in await _open(db, practice_id):
        await _lock_if_reworded(db, project.id, rules, rule_ids)
        target = _Target(db, project, await _copies(db, project.id), actor_id)
        changes = await _sync(target, rules, rule_ids)
        if changes.changed:
            changed[project.id] = changes
    return changed


async def _open(db: AsyncSession, practice_id: str) -> list[AuditProject]:
    rows = await db.scalars(
        select(AuditProject)
        .where(AuditProject.practice_id == practice_id, AuditProject.status == AUDIT_OPEN)
        .order_by(AuditProject.created_at, AuditProject.id)
        .with_for_update(read=True)
    )
    return list(rows.all())


async def _lock_if_reworded(
    db: AsyncSession, project_id: str, rules: Mapping[str, AuditPracticeRule], rule_ids: list[str]
) -> None:
    copies = await db.execute(
        select(AuditProjectRule.practice_rule_id, AuditProjectRule.params).where(
            AuditProjectRule.project_id == project_id, AuditProjectRule.practice_rule_id.in_(rule_ids)
        )
    )
    if any(rule_id in rules and reworded(params, rules[rule_id].params) for rule_id, params in copies.tuples()):
        await hold_rules_lock(db, project_id)


async def _copies(db: AsyncSession, project_id: str) -> Copies:
    rows = await db.scalars(
        select(AuditProjectRule)
        .where(AuditProjectRule.project_id == project_id, AuditProjectRule.practice_rule_id.is_not(None))
        .with_for_update()
    )
    return {copy.practice_rule_id: copy for copy in rows.all() if copy.practice_rule_id is not None}


async def _sync(target: _Target, rules: Mapping[str, AuditPracticeRule], rule_ids: list[str]) -> CopyChanges:
    for rule_id in dict.fromkeys(rule_ids):
        if rule_id in rules:
            _mirror_into(target, rules[rule_id])
    await target.db.flush()
    await _forget_reworded(target)
    return target.changes


async def _forget_reworded(target: _Target) -> None:
    for copy_id in target.changes.reworded:
        await forget_answers(target.db, copy_id)


def _mirror_into(target: _Target, rule: AuditPracticeRule) -> None:
    copy = target.copies.get(rule.id)
    if copy is None and rule.status != RULE_APPROVED:
        return
    before = None if copy is None else copy.status
    if copy is None:
        copy = target.copies[rule.id] = _new_copy(target, rule)
        target.db.add(copy)
    elif not _differs(copy, rule):
        return
    elif reworded(copy.params, rule.params):
        target.changes.reworded.append(copy.id)
    _mirror(copy, rule)
    target.changes.changed = True
    if copy.status == RULE_APPROVED and before != RULE_APPROVED:
        target.changes.in_force.append(copy.id)


def _new_copy(target: _Target, rule: AuditPracticeRule) -> AuditProjectRule:
    return AuditProjectRule(
        id=new_id(),
        practice_id=rule.practice_id,
        project_id=target.project.id,
        practice_rule_id=rule.id,
        draft_id=rule.draft_id,
        kind=rule.kind,
        params={},
        source=rule.source,
        status=RULE_PROPOSED,
        created_by=target.actor_id,
    )


def _differs(copy: AuditProjectRule, rule: AuditPracticeRule) -> bool:
    return (copy.params, copy.status) != (dict(rule.params), _copy_status(copy, rule))


def _mirror(copy: AuditProjectRule, rule: AuditPracticeRule) -> None:
    copy.params, copy.status = dict(rule.params), _copy_status(copy, rule)
    copy.edited_by, copy.edited_at = rule.edited_by, rule.edited_at
    in_force = copy.status == RULE_APPROVED
    copy.approved_by, copy.approved_at = (rule.approved_by, rule.approved_at) if in_force else (None, None)
    if copy.status == RULE_REMOVED:
        copy.removed_by, copy.removed_at = rule.removed_by, rule.removed_at


def _copy_status(copy: AuditProjectRule, rule: AuditPracticeRule) -> str:
    if rule.status == RULE_APPROVED and copy.excluded_at is not None:
        return RULE_EXCLUDED
    return rule.status
