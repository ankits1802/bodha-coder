from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Actor
from app.core.errors import Conflict, Invalid
from app.models import Analysis, Note
from app.services.audit_guard import refuse_audit_note
from app.services.audit_wording import aligned_audit
from app.services.compliance_queries import refuse_query_sender
from app.services.finding import VISIT_KIND, Finding
from app.services.fix_items import FixItem, fix_identity, fix_items
from app.services.placement import current_findings
from app.services.query_governance import repeat_query_blocked
from app.services.review_actions import new_decision, open_note
from app.services.standing_choices import note_decisions
from app.services.written_questions import WrittenInput

__all__ = [
    "ALREADY_ASKED",
    "INCLUDED",
    "LEFT_OUT",
    "FixInput",
    "FixState",
    "choose_fixes",
    "fix_questions",
    "fix_states",
    "leave_out",
    "note_fix_items",
    "sent_fixes",
]

INCLUDED = "ask"
LEFT_OUT = "skip"
ALREADY_ASKED = "this item was already sent to the provider"
UNKNOWN = "unknown item to fix: {key}"


@dataclass(frozen=True)
class FixInput(WrittenInput):
    key: str = ""


@dataclass(frozen=True)
class FixState:
    item: FixItem
    asked: bool
    left_out: bool


async def note_fix_items(db: AsyncSession, note: Note, findings: Sequence[Finding]) -> list[FixItem]:
    analysis = await db.get(Analysis, note.current_analysis_id) if note.current_analysis_id else None
    if analysis is None:
        return []
    visit = next((finding for finding in findings if finding.kind == VISIT_KIND), None)
    return fix_items(findings, aligned_audit((analysis.report or {}).get("audit"), visit))


async def fix_states(db: AsyncSession, note: Note, items: Sequence[FixItem]) -> list[FixState]:
    asked = set(await repeat_query_blocked(db, note, [key for item in items for key in item.asked_keys]))
    decided = {row.suggestion_key: row.choice for row in await note_decisions(db, note.id)}
    states = []
    for item in items:
        sent = any(key in asked for key in item.asked_keys)
        states.append(FixState(item, sent, not sent and decided.get(item.identity) == LEFT_OUT))
    return states


async def choose_fixes(db: AsyncSession, actor: Actor, note_id: str, choices: Mapping[str, bool]) -> Note:
    note = await open_note(db, actor, note_id)
    refuse_audit_note(note)
    refuse_query_sender(actor, note)
    await _open_items(db, note, choices.keys())
    for key, left_out in choices.items():
        db.add(new_decision(note, actor, fix_identity(key), LEFT_OUT if left_out else INCLUDED, None))
    await db.commit()
    return note


async def leave_out(db: AsyncSession, actor: Actor, note: Note, keys: Sequence[str]) -> None:
    for item in await _open_items(db, note, keys):
        db.add(new_decision(note, actor, item.identity, LEFT_OUT, None))


async def sent_fixes(db: AsyncSession, note: Note, written: Sequence[WrittenInput]) -> dict[str, FixItem]:
    keys = [item.key for item in written if isinstance(item, FixInput)]
    if not keys:
        return {}
    if len(set(keys)) < len(keys):
        raise Invalid("each item to fix is sent once")
    found = {item.key: item for item in await note_fix_items(db, note, await current_findings(db, note))}
    return {key: _known(found, key) for key in keys}


def fix_questions(
    written: Sequence[WrittenInput], questions: Sequence[dict[str, Any]], fixes: Mapping[str, FixItem]
) -> list[dict[str, Any]]:
    return [
        _with_fix(question, fixes[item.key]) if isinstance(item, FixInput) else question
        for item, question in zip(written, questions, strict=True)
    ]


def _with_fix(question: dict[str, Any], item: FixItem) -> dict[str, Any]:
    detail = {"detail": item.provider_detail} if item.provider_detail else {}
    return {**question, "topic": item.topic, "fix_key": item.key, "fix_group": item.group, **detail}


async def _open_items(db: AsyncSession, note: Note, keys: Iterable[str]) -> list[FixItem]:
    wanted = list(dict.fromkeys(keys))
    if not wanted:
        return []
    items = await note_fix_items(db, note, await current_findings(db, note))
    states = {state.item.key: state for state in await fix_states(db, note, items)}
    chosen = [_known(states, key) for key in wanted]
    if any(state.asked for state in chosen):
        raise Conflict(ALREADY_ASKED)
    return [state.item for state in chosen]


def _known[T](found: Mapping[str, T], key: str) -> T:
    if key not in found:
        raise Invalid(UNKNOWN.format(key=key))
    return found[key]
