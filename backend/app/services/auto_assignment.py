from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import hold_transaction_lock
from app.core.errors import Invalid
from app.core.roles import CODER_ROLE
from app.models import Note, NoteChange, Practice, User
from app.models.tables import QUEUE_STATUSES
from app.services.assignment import ASSIGNED, ASSIGNEE_FIELD
from app.services.audit_guard import is_audit_note, outside_audits
from app.services.audit_log import SystemActor, record_system_access
from app.services.memberships import active_members
from app.services.note_change_history import record_note_change

__all__ = [
    "ASSIGNER",
    "AUTO_ASSIGN_OFF",
    "MAX_CHOSEN_CODERS",
    "NOT_A_CODER",
    "SETUP_KEY",
    "AutoAssign",
    "Coder",
    "active_coders",
    "assign_on_placement",
    "auto_assign_detail",
    "auto_assign_settings",
    "checked_auto_assign",
    "stored_auto_assign",
]

SETUP_KEY = "auto_assign"
SETTINGS_VERSION = 1
MAX_CHOSEN_CODERS = 200
READY = "ready"
COMPLIANCE_LANE = "compliance"
LOCK_PREFIX = "auto assignment:"
ASSIGNER = SystemActor("bodha-assignment", "Bodha")
NOT_A_CODER = "only active coders of this practice can be chosen"
UNKNOWN_VERSION, UNREADABLE = "of an unknown version", "unreadable"
logger = logging.getLogger("bodha.assignment")


@dataclass(frozen=True)
class AutoAssign:
    on: bool
    coders: tuple[str, ...]


@dataclass(frozen=True)
class Coder:
    id: str
    name: str


AUTO_ASSIGN_OFF = AutoAssign(on=False, coders=())


def auto_assign_settings(practice: Practice) -> AutoAssign:
    stored = practice.setup.get(SETUP_KEY)
    if stored is None:
        return AUTO_ASSIGN_OFF
    if not isinstance(stored, Mapping) or stored.get("version") != SETTINGS_VERSION:
        return _left_off(practice, UNKNOWN_VERSION, _kind(stored))
    on, coders = stored.get("on"), stored.get("coders")
    if not isinstance(on, bool) or not isinstance(coders, list):
        return _left_off(practice, UNREADABLE, f"on {_kind(on)}, coders {_kind(coders)}")
    return AutoAssign(on=on, coders=tuple(str(coder) for coder in coders))


def _kind(value: object) -> str:
    return type(value).__name__


def _left_off(practice: Practice, fault: str, kinds: str) -> AutoAssign:
    logger.warning(
        "practice %s has automatic assignment settings %s (%s); new notes are not assigned", practice.id, fault, kinds
    )
    return AUTO_ASSIGN_OFF


def stored_auto_assign(settings: AutoAssign) -> dict[str, Any]:
    return {"version": SETTINGS_VERSION, "on": settings.on, "coders": list(settings.coders)}


def auto_assign_detail(settings: AutoAssign) -> str:
    if not settings.on:
        return "assign new notes automatically off"
    chosen = f"{len(settings.coders)} chosen coders" if settings.coders else "every coder"
    return f"assign new notes automatically on, to {chosen}"


async def active_coders(db: AsyncSession, practice_id: str) -> list[Coder]:
    query = active_members(practice_id, User.id, User.name, roles=(CODER_ROLE,)).order_by(User.name, User.id)
    return [Coder(*row) for row in (await db.execute(query)).tuples()]


async def checked_auto_assign(db: AsyncSession, practice_id: str, *, on: bool, coders: Sequence[str]) -> AutoAssign:
    chosen = sorted(set(coders))
    if len(chosen) > MAX_CHOSEN_CODERS:
        raise Invalid(f"choose at most {MAX_CHOSEN_CODERS} coders")
    active = {coder.id for coder in await active_coders(db, practice_id)}
    if any(coder not in active for coder in chosen):
        raise Invalid(NOT_A_CODER)
    return AutoAssign(on=on, coders=tuple(chosen))


async def assign_on_placement(db: AsyncSession, note: Note) -> None:
    settings = auto_assign_settings(await db.get_one(Practice, note.practice_id))
    if not settings.on or not await _assignable(db, note):
        return
    await hold_transaction_lock(db, LOCK_PREFIX + note.practice_id)
    coder = await _next_coder(db, note.practice_id, settings.coders)
    if coder is None:
        return
    record_note_change(db, None, note, ASSIGNEE_FIELD, old=None, new=coder.id)
    note.assigned_to = coder.id
    record_system_access(db, ASSIGNER, note.practice_id, ASSIGNED, note_id=note.id, detail=f"to {coder.name}")


async def _assignable(db: AsyncSession, note: Note) -> bool:
    if note.status != READY or note.lane == COMPLIANCE_LANE or is_audit_note(note):
        return False
    if await db.scalar(select(Note.assigned_to).where(Note.id == note.id)) is not None:
        return False
    by_hand = await db.scalar(
        select(NoteChange.id)
        .where(NoteChange.note_id == note.id, NoteChange.field == ASSIGNEE_FIELD, NoteChange.actor_id.is_not(None))
        .limit(1)
    )
    return by_hand is None


async def _next_coder(db: AsyncSession, practice_id: str, chosen: Sequence[str]) -> Coder | None:
    coders = [coder for coder in await active_coders(db, practice_id) if not chosen or coder.id in chosen]
    if not coders:
        return None
    rows = await db.execute(
        select(Note.assigned_to, func.count())
        .where(
            Note.practice_id == practice_id,
            Note.assigned_to.in_([coder.id for coder in coders]),
            Note.status.in_(QUEUE_STATUSES),
            outside_audits(),
        )
        .group_by(Note.assigned_to)
    )
    open_notes = dict(rows.tuples().all())
    return min(coders, key=lambda coder: (open_notes.get(coder.id, 0), coder.name, coder.id))
