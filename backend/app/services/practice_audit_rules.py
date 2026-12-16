from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Actor
from app.core.errors import Forbidden, NotFound
from app.core.roles import ADMINS, AUDITORS
from app.models.quality import RULE_APPROVED, RULE_PROPOSED, AuditPracticeRule
from app.services import rule_lifecycle
from app.services.audit_log import record_access
from app.services.rule_copies import hold_practice_rules_lock, practice_rules_of, sync_open_projects
from app.services.rule_jobs import practice_rules_pending, request_reevaluation
from app.services.rule_lifecycle import rule_view

__all__ = [
    "NOT_AN_EDITOR",
    "NOT_A_READER",
    "NO_RULE",
    "approve_practice_rule",
    "edit_practice_rule",
    "refuse_non_editor",
    "remove_practice_rule",
    "rules_of_practice",
]

NO_RULE = "rule not found"
NOT_A_READER = "only an admin, a coder or compliance can see the practice's rules"
NOT_AN_EDITOR = "only an admin can change the practice's rules"
APPROVED, EDITED, REMOVED = "approved practice rule", "edited practice rule", "removed practice rule"
ALONE: Mapping[str, AuditPracticeRule] = {}


def refuse_non_editor(actor: Actor) -> None:
    if actor.role not in ADMINS:
        raise Forbidden(NOT_AN_EDITOR)


async def rules_of_practice(db: AsyncSession, actor: Actor) -> dict[str, Any]:
    if actor.role not in AUDITORS:
        raise Forbidden(NOT_A_READER)
    rules = list((await practice_rules_of(db, actor.practice_id)).values())
    return {
        "rules": [rule_view(rule, 0) for rule in rules],
        "approved": sum(rule.status == RULE_APPROVED for rule in rules),
        "proposed": sum(rule.status == RULE_PROPOSED for rule in rules),
        "pending": await practice_rules_pending(db, actor.practice_id),
    }


async def approve_practice_rule(db: AsyncSession, actor: Actor, rule_id: str) -> dict[str, Any]:
    rule = await _rule_for(db, actor, rule_id)
    if rule_lifecycle.approve(rule, ALONE, actor):
        await _changed(db, actor, rule, APPROVED)
    await db.commit()
    return await rules_of_practice(db, actor)


async def edit_practice_rule(db: AsyncSession, actor: Actor, rule_id: str, params: Mapping[str, Any]) -> dict[str, Any]:
    rule = await _rule_for(db, actor, rule_id)
    rule_lifecycle.edit(rule, params, ALONE, actor)
    await _changed(db, actor, rule, EDITED)
    await db.commit()
    return await rules_of_practice(db, actor)


async def remove_practice_rule(db: AsyncSession, actor: Actor, rule_id: str) -> dict[str, Any]:
    rule = await _rule_for(db, actor, rule_id)
    rule_lifecycle.remove(rule, ALONE, actor)
    await _changed(db, actor, rule, REMOVED)
    await db.commit()
    return await rules_of_practice(db, actor)


async def _rule_for(db: AsyncSession, actor: Actor, rule_id: str) -> AuditPracticeRule:
    refuse_non_editor(actor)
    await hold_practice_rules_lock(db, actor.practice_id)
    rule = await db.get(AuditPracticeRule, rule_id, with_for_update=True)
    if rule is None or rule.practice_id != actor.practice_id:
        raise NotFound(NO_RULE)
    return rule


async def _changed(db: AsyncSession, actor: Actor, rule: AuditPracticeRule, action: str) -> None:
    changed = await sync_open_projects(db, actor.practice_id, [rule.id], actor.user.id)
    request_reevaluation(db, actor.practice_id, changed)
    record_access(db, actor, action, detail=f"practice rule {rule.id}")
