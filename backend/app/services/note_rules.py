from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.codes.project_rules import CUSTOM, RuleSpec, rule_part_ids, shown_status
from app.models import Note
from app.models.quality import AuditProjectRule
from app.services.rule_answers import quotes_for_note
from app.services.rule_checks import live_rules, note_hit_ids, read_note_facts, specs_of

__all__ = ["note_rules"]


async def note_rules(db: AsyncSession, note: Note) -> list[dict[str, Any]]:
    if note.project_id is None:
        return []
    rules = await live_rules(db, note.project_id)
    specs = specs_of(rules)
    if not specs.approved:
        return []
    kinds = specs.kinds_read()
    facts = await read_note_facts(db, note, kinds)
    hits = await note_hit_ids(db, note.id)
    quotes = await quotes_for_note(db, note.id) if CUSTOM in kinds else {}
    approved = {spec.id: spec for spec in specs.approved}
    return [
        _view(
            rule,
            shown_status(approved[rule.id], facts, specs.live, hit=rule.id in hits),
            _quote(approved[rule.id], quotes),
        )
        for rule in rules
        if rule.id in approved
    ]


def _view(rule: AuditProjectRule, status: str, quote: str | None) -> dict[str, Any]:
    return {
        "id": rule.id,
        "kind": rule.kind,
        "params": dict(rule.params),
        "source": rule.source,
        "status": status,
        "quote": quote,
    }


def _quote(rule: RuleSpec, quotes: Mapping[str, str | None]) -> str | None:
    return next((quotes[rule_id] for rule_id in [rule.id, *rule_part_ids(rule)] if quotes.get(rule_id)), None)
