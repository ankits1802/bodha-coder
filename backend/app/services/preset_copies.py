from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.codes.specialties import specialty_named
from app.models import Provider, new_id, utcnow
from app.models.quality import (
    AUDIT_OPEN,
    RULE_APPROVED,
    RULE_EXCLUDED,
    RULE_REMOVED,
    RULE_SOURCE_LENGTH,
    AuditProject,
    AuditProjectRule,
)
from app.services.rule_answers import forget_answers, reworded
from app.services.rule_checks import hold_rules_lock
from app.services.rule_copies import hold_practice_rules_lock
from app.services.rule_jobs import request_reevaluation
from app.services.specialty_rules import lists_on, rules_of_specialty

__all__ = ["copy_presets_into_project", "sync_presets"]

Rules = Mapping[str, Mapping[str, Any]]


@dataclass(frozen=True)
class _Target:
    db: AsyncSession
    project: AuditProject
    actor_id: str


async def copy_presets_into_project(db: AsyncSession, project: AuditProject, actor_id: str) -> None:
    if not lists_on(project.practice_id):
        return
    await hold_practice_rules_lock(db, project.practice_id)
    await _sync(_Target(db, project, actor_id), await _rules_for(db, project))


async def sync_presets(db: AsyncSession, practice_id: str, provider_ids: list[str], actor_id: str) -> None:
    if not provider_ids or not lists_on(practice_id):
        return
    await hold_practice_rules_lock(db, practice_id)
    projects = await db.scalars(
        select(AuditProject)
        .where(
            AuditProject.practice_id == practice_id,
            AuditProject.status == AUDIT_OPEN,
            AuditProject.provider_id.in_(provider_ids),
        )
        .order_by(AuditProject.created_at, AuditProject.id)
        .with_for_update(read=True)
    )
    changed = [
        project.id
        for project in projects.all()
        if await _sync(_Target(db, project, actor_id), await _rules_for(db, project))
    ]
    request_reevaluation(db, practice_id, changed)


async def _rules_for(db: AsyncSession, project: AuditProject) -> Rules:
    provider = await db.get_one(Provider, project.provider_id)
    specialty = specialty_named(provider.specialty)
    if specialty is None:
        return {}
    listed = await rules_of_specialty(db, project.practice_id, specialty.key, provider.id)
    return {rule["id"]: rule for rule in listed.rules}


async def _sync(target: _Target, rules: Rules) -> bool:
    db, project_id = target.db, target.project.id
    copied = select(AuditProjectRule).where(
        AuditProjectRule.project_id == project_id, AuditProjectRule.preset_rule.is_not(None)
    )
    asked = {copy.preset_rule: dict(copy.params) for copy in (await db.scalars(copied)).all()}
    if any(key in asked and reworded(asked[key], rule["params"]) for key, rule in rules.items()):
        await hold_rules_lock(db, project_id)
    copies = {copy.preset_rule: copy for copy in (await db.scalars(copied.with_for_update())).all()}
    changed = [await _mirror(target, copies.get(key), rule) for key, rule in rules.items()]
    gone = [copy for key, copy in copies.items() if key not in rules and copy.status != RULE_REMOVED]
    for copy in gone:
        _remove(copy, target.actor_id)
    await db.flush()
    return any(changed) or bool(gone)


async def _mirror(target: _Target, copy: AuditProjectRule | None, rule: Mapping[str, Any]) -> bool:
    if copy is None:
        target.db.add(_new_copy(target, rule))
        return True
    status = RULE_EXCLUDED if copy.excluded_at is not None else RULE_APPROVED
    if (copy.params, copy.status) == (rule["params"], status):
        return False
    if reworded(copy.params, rule["params"]):
        await forget_answers(target.db, copy.id)
        copy.edited_by, copy.edited_at = target.actor_id, utcnow()
    copy.params = dict(rule["params"])
    if copy.status != status:
        copy.status, copy.removed_by, copy.removed_at = status, None, None
        in_force = status == RULE_APPROVED
        copy.approved_by, copy.approved_at = (target.actor_id, utcnow()) if in_force else (None, None)
    return True


def _new_copy(target: _Target, rule: Mapping[str, Any]) -> AuditProjectRule:
    return AuditProjectRule(
        id=new_id(),
        practice_id=target.project.practice_id,
        project_id=target.project.id,
        preset_rule=rule["id"],
        kind=rule["kind"],
        params=dict(rule["params"]),
        source=rule["source"][:RULE_SOURCE_LENGTH],
        status=RULE_APPROVED,
        created_by=target.actor_id,
        approved_by=target.actor_id,
        approved_at=utcnow(),
    )


def _remove(copy: AuditProjectRule, actor_id: str) -> None:
    copy.status, copy.removed_by, copy.removed_at = RULE_REMOVED, actor_id, utcnow()
    copy.approved_by, copy.approved_at = None, None
