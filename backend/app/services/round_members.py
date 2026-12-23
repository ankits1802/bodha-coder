from __future__ import annotations

import random
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import ColumnElement, Exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.roles import CODER_ROLE
from app.models import VOIDED, Decision, Note, User, utcnow
from app.models.review_rounds import (
    AGREED,
    APPROVABLE,
    CHANGED,
    CHECKING,
    ENDED,
    OPEN_ROUND_STATUSES,
    SAMPLED_GROUPS,
    ReviewRound,
    RoundNote,
)
from app.services.memberships import active_members
from app.services.override_reasons import agrees_with_bodha
from app.services.round_sampling import passes
from app.services.standing_choices import decided_findings

__all__ = [
    "SampleCheck",
    "advance",
    "assign_samples",
    "departed_samples",
    "kept_by_round",
    "leave_if_moved",
    "live_member",
    "live_membership",
    "lock_open_rounds",
    "locked_round",
    "on_approved",
    "reading_closed",
    "release",
    "round_scope",
    "samples_to_check",
    "sampling_closed",
    "skip",
]

WIDEN_SEED_OFFSET = 1


@dataclass(frozen=True)
class SampleCheck:
    result: str
    checked_by: str


async def locked_round(db: AsyncSession, round_id: str) -> ReviewRound:
    return await db.get_one(ReviewRound, round_id, with_for_update=True, populate_existing=True)


async def lock_open_rounds(db: AsyncSession, note_ids: list[str]) -> None:
    if not note_ids:
        return
    live = select(RoundNote.round_id).where(RoundNote.note_id.in_(note_ids), RoundNote.released_at.is_(None))
    rounds = select(ReviewRound.id).where(ReviewRound.id.in_(live), ReviewRound.status.in_(OPEN_ROUND_STATUSES))
    await db.execute(rounds.order_by(ReviewRound.id).with_for_update())


async def live_membership(db: AsyncSession, note_id: str) -> tuple[RoundNote, ReviewRound] | None:
    row = (
        await db.execute(
            select(RoundNote, ReviewRound)
            .join(ReviewRound, ReviewRound.id == RoundNote.round_id)
            .where(
                RoundNote.note_id == note_id,
                RoundNote.released_at.is_(None),
                ReviewRound.status.in_(OPEN_ROUND_STATUSES),
            )
        )
    ).first()
    return (row[0], row[1]) if row else None


async def live_member(db: AsyncSession, round_id: str, note_id: str) -> RoundNote | None:
    return await db.scalar(
        select(RoundNote)
        .where(RoundNote.round_id == round_id, RoundNote.note_id == note_id, RoundNote.released_at.is_(None))
        .execution_options(populate_existing=True)
    )


def reading_closed(note_id: Any, analysis_id: Any) -> Exists:
    return (
        select(RoundNote.id)
        .join(ReviewRound, ReviewRound.id == RoundNote.round_id)
        .where(
            RoundNote.note_id == note_id,
            RoundNote.analysis_id == analysis_id,
            or_(RoundNote.result == CHANGED, RoundNote.skipped.is_(True), ReviewRound.status == ENDED),
        )
        .exists()
    )


def round_scope(project_id: str | None) -> ColumnElement[bool]:
    return ReviewRound.project_id.is_(None) if project_id is None else ReviewRound.project_id == project_id


async def samples_to_check(db: AsyncSession, practice_id: str, *, project_id: str | None = None) -> dict[str, int]:
    rows = await db.execute(
        select(ReviewRound.level_group, func.count())
        .select_from(RoundNote)
        .join(ReviewRound, ReviewRound.id == RoundNote.round_id)
        .join(Note, Note.id == RoundNote.note_id)
        .where(
            RoundNote.practice_id == practice_id,
            round_scope(project_id),
            Note.status != VOIDED,
            RoundNote.sampled.is_(True),
            RoundNote.result.is_(None),
            RoundNote.released_at.is_(None),
            ReviewRound.status.in_(OPEN_ROUND_STATUSES),
        )
        .group_by(ReviewRound.level_group)
    )
    found = dict(rows.tuples().all())
    return {group: found.get(group, 0) for group in SAMPLED_GROUPS}


async def sampling_closed(db: AsyncSession, note: Note) -> bool:
    return bool(await db.scalar(select(reading_closed(note.id, note.current_analysis_id))))


async def kept_by_round(db: AsyncSession, note: Note) -> bool:
    return await live_membership(db, note.id) is not None or await sampling_closed(db, note)


async def leave_if_moved(db: AsyncSession, note: Note, left_as: str | None) -> None:
    found = await live_membership(db, note.id)
    if found is None:
        if left_as == CHANGED:
            await _count_departure(db, note)
        return
    if not _moved(note, *found):
        return
    locked = await _locked_member(db, note.id)
    if locked is None:
        return
    member, round_ = locked
    unchecked = member.sampled and member.result is None
    await release(db, member, round_, result=left_as if unchecked else None)


async def _count_departure(db: AsyncSession, note: Note) -> None:
    round_id = await db.scalar(
        select(RoundNote.round_id)
        .join(ReviewRound, ReviewRound.id == RoundNote.round_id)
        .where(
            RoundNote.note_id == note.id,
            RoundNote.analysis_id == note.current_analysis_id,
            RoundNote.sampled.is_(True),
            RoundNote.result == AGREED,
            ReviewRound.status.in_(OPEN_ROUND_STATUSES),
        )
    )
    if round_id is not None:
        await advance(db, await locked_round(db, round_id))


async def departed_samples(db: AsyncSession, members: Iterable[RoundNote]) -> set[str]:
    readings = {(member.note_id, member.analysis_id): member.id for member in members if member.result == AGREED}
    if not readings:
        return set()
    rows = await db.scalars(
        select(Decision).where(Decision.note_id.in_({note_id for note_id, _ in readings})).order_by(Decision.created_at)
    )
    latest = {
        (row.note_id, row.analysis_id, row.suggestion_key): row
        for row in rows
        if (row.note_id, row.analysis_id) in readings
    }
    found = await decided_findings(db, list(latest.values()))
    return {
        readings[(note_id, analysis_id)]
        for (note_id, analysis_id, key), row in latest.items()
        if (finding := found.get((analysis_id, key))) and not agrees_with_bodha([finding], {key: row.choice})
    }


async def on_approved(db: AsyncSession, note: Note, check: SampleCheck | None) -> None:
    locked = await _locked_member(db, note.id)
    if locked is None:
        return
    member, round_ = locked
    same_reading = note.current_analysis_id == member.analysis_id
    if check is not None and same_reading and member.sampled and member.result is None:
        member.result, member.checked_by, member.checked_at = check.result, check.checked_by, utcnow()
    if round_.status == APPROVABLE and member.result != CHANGED:
        member.released_at = utcnow()
        return
    await release(db, member, round_, result=None)


def skip(member: RoundNote) -> None:
    member.released_at, member.skipped = utcnow(), True


async def release(db: AsyncSession, member: RoundNote, round_: ReviewRound, *, result: str | None) -> None:
    member.released_at = utcnow()
    if result is not None:
        member.result = result
    await db.flush()
    if member.sampled and member.result is None:
        await _replace(db, round_, member)
    await advance(db, round_)


async def advance(db: AsyncSession, round_: ReviewRound) -> None:
    if round_.status not in OPEN_ROUND_STATUSES:
        return
    members = list(
        await db.scalars(
            select(RoundNote).where(RoundNote.round_id == round_.id).execution_options(populate_existing=True)
        )
    )
    sampled = [member for member in members if member.sampled]
    if any(member.result is None and member.released_at is None for member in sampled):
        round_.status = CHECKING
        return
    checked = sum(member.result is not None for member in sampled)
    misses = sum(member.result == CHANGED for member in sampled) + len(await departed_samples(db, sampled))
    if passes(checked, misses, round_.pass_percent):
        round_.status = APPROVABLE
    elif _can_recover(round_, members, checked, misses) and await _widen(db, round_, members, checked):
        round_.status = CHECKING
    else:
        _end(round_, members)


async def assign_samples(db: AsyncSession, round_: ReviewRound, note_ids: list[str], *, fallback: str | None) -> None:
    people = await _coders(db, round_.practice_id) or ([fallback] if fallback else [])
    if not people or not note_ids:
        return
    free = await _unassigned(db, note_ids)
    for index, note_id in enumerate(sorted(note_ids)):
        if note_id in free:
            free[note_id].assigned_to = people[(round_.seed + index) % len(people)]


async def _locked_member(db: AsyncSession, note_id: str) -> tuple[RoundNote, ReviewRound] | None:
    found = await live_membership(db, note_id)
    if found is None:
        return None
    round_ = await locked_round(db, found[1].id)
    member = await live_member(db, round_.id, note_id)
    if member is None or round_.status not in OPEN_ROUND_STATUSES:
        return None
    return member, round_


def _moved(note: Note, member: RoundNote, round_: ReviewRound) -> bool:
    return not (
        note.status == "ready"
        and note.sampleable
        and note.level_group == round_.level_group
        and note.current_analysis_id == member.analysis_id
    )


async def _replace(db: AsyncSession, round_: ReviewRound, member: RoundNote) -> None:
    if round_.status != CHECKING:
        return
    rest = await _unsampled_live(db, round_.id)
    if not rest:
        return
    chosen = random.Random(f"{round_.seed}:{member.note_id}").choice(rest)
    chosen.sampled = True
    await assign_samples(db, round_, [chosen.note_id], fallback=round_.drawn_by)


async def _unsampled_live(db: AsyncSession, round_id: str) -> list[RoundNote]:
    rows = await db.scalars(
        select(RoundNote)
        .where(RoundNote.round_id == round_id, RoundNote.sampled.is_(False), RoundNote.released_at.is_(None))
        .order_by(RoundNote.note_id)
    )
    return list(rows.all())


def _can_recover(round_: ReviewRound, members: list[RoundNote], count: int, misses: int) -> bool:
    rest = sum(1 for member in members if not member.sampled and member.released_at is None)
    more = min(count, rest)
    return not round_.widened and more > 0 and passes(count + more, misses, round_.pass_percent)


def _end(round_: ReviewRound, members: list[RoundNote]) -> None:
    now = utcnow()
    for member in members:
        if member.released_at is None:
            member.released_at = now
    round_.status = ENDED


async def _widen(db: AsyncSession, round_: ReviewRound, members: list[RoundNote], count: int) -> bool:
    round_.widened = True
    rest = sorted((member for member in members if not member.sampled and member.released_at is None), key=_by_note)
    chosen = random.Random(round_.seed + WIDEN_SEED_OFFSET).sample(rest, min(count, len(rest)))
    for member in chosen:
        member.sampled = True
    await assign_samples(db, round_, [member.note_id for member in chosen], fallback=round_.drawn_by)
    return bool(chosen)


async def _coders(db: AsyncSession, practice_id: str) -> list[str]:
    rows = await db.scalars(active_members(practice_id, User.id, roles=(CODER_ROLE,)).order_by(User.id))
    return list(rows.all())


async def _unassigned(db: AsyncSession, note_ids: list[str]) -> dict[str, Note]:
    rows = await db.scalars(
        select(Note)
        .where(Note.id.in_(note_ids), Note.assigned_to.is_(None))
        .with_for_update(skip_locked=True)
        .execution_options(populate_existing=True)
    )
    return {note.id: note for note in rows}


def _by_note(member: RoundNote) -> str:
    return member.note_id
