from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from app.codes.project_rules import ALL_OF, RuleSpec, checked_params, rule_part_ids
from app.core.deps import Actor
from app.core.errors import Conflict, Invalid
from app.models import utcnow
from app.models.quality import RULE_APPROVED, RULE_PROPOSED, RULE_REMOVED, RuleColumns

__all__ = [
    "NOT_COMBINABLE",
    "PART_OF_COMBINED",
    "REMOVED_RULE",
    "approve",
    "combinations_by_part",
    "edit",
    "live_specs",
    "remove",
    "rule_view",
]

REMOVED_RULE = "this rule was removed"
NOT_COMBINABLE = "a combined rule joins rules of the same list that are not removed and not combined themselves"
PART_OF_COMBINED = "this rule is part of a combined rule; remove the combined rule first"


def rule_view(
    rule: RuleColumns,
    hits: int,
    *,
    unchecked: int = 0,
    part_of: Sequence[str] = (),
    practice_rule_id: str | None = None,
    preset_rule: str | None = None,
) -> dict[str, Any]:
    return {
        "id": rule.id,
        "kind": rule.kind,
        "params": dict(rule.params),
        "source": rule.source,
        "status": rule.status,
        "hits": hits,
        "unchecked": unchecked,
        "part_of": list(part_of),
        "practice_rule_id": practice_rule_id,
        "preset_rule": preset_rule,
    }


def live_specs(rules: Iterable[RuleColumns]) -> list[RuleSpec]:
    return [RuleSpec(rule.id, rule.kind, dict(rule.params)) for rule in rules if rule.status != RULE_REMOVED]


def combinations_by_part(rules: Iterable[RuleSpec]) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for rule in rules:
        for part in rule_part_ids(rule):
            found.setdefault(part, []).append(rule.id)
    return found


def approve(rule: RuleColumns, siblings: Mapping[str, RuleColumns], actor: Actor) -> bool:
    _refuse_removed(rule)
    if rule.status == RULE_APPROVED:
        return False
    if rule.kind == ALL_OF:
        _refuse_uncombinable(siblings, rule.params["rule_ids"], rule.id)
    rule.status, rule.approved_by, rule.approved_at = RULE_APPROVED, actor.user.id, utcnow()
    return True


def edit(rule: RuleColumns, params: Mapping[str, Any], siblings: Mapping[str, RuleColumns], actor: Actor) -> None:
    _refuse_removed(rule)
    try:
        checked = checked_params(rule.kind, params)
    except ValueError as error:
        raise Invalid(str(error)) from error
    if rule.kind == ALL_OF:
        _refuse_uncombinable(siblings, checked["rule_ids"], rule.id)
    rule.params, rule.edited_by, rule.edited_at = checked, actor.user.id, utcnow()
    rule.status, rule.approved_by, rule.approved_at = RULE_PROPOSED, None, None


def remove(rule: RuleColumns, siblings: Mapping[str, RuleColumns], actor: Actor) -> None:
    _refuse_removed(rule)
    if combinations_by_part(live_specs(siblings.values())).get(rule.id):
        raise Conflict(PART_OF_COMBINED)
    rule.status, rule.removed_by, rule.removed_at = RULE_REMOVED, actor.user.id, utcnow()
    rule.approved_by, rule.approved_at = None, None


def _refuse_removed(rule: RuleColumns) -> None:
    if rule.status == RULE_REMOVED:
        raise Conflict(REMOVED_RULE)


def _refuse_uncombinable(siblings: Mapping[str, RuleColumns], rule_ids: Sequence[str], own_id: str) -> None:
    found = [siblings.get(rule_id) for rule_id in dict.fromkeys(rule_ids)]
    usable = [rule for rule in found if rule is not None and rule.status != RULE_REMOVED and rule.kind != ALL_OF]
    if own_id in rule_ids or len(usable) != len(set(rule_ids)):
        raise Invalid(NOT_COMBINABLE)
