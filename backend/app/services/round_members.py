from __future__ import annotations

import random

from sqlalchemy import exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Note, PracticeMembership, utcnow
from app.models.review_rounds import (
    AGREED,
    APPROVABLE,
    CHANGED,
    CHECKING,
    ENDED,
    OPEN_ROUND_STATUSES,
    ReviewRound,
    RoundNote,
)
from app.services.round_sampling import passes

__all__ = [
    "CODER_ROLE",
    "advance",
    "assign_samples",
    "leave_if_moved",
    "live_membership",
    "locked_round",
    "on_approved",
    "release",
    "sampling_closed",
]

CODER_ROLE = "coder"
WIDEN_SEED_OFFSET = 1


async def locked_round(db: AsyncSession, round_id: str) -> ReviewRound:
    return await db.get_one(ReviewRound, round_id, with_for_update=True, populate_existing=True)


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


async def sampling_closed(db: AsyncSession, note: Note) -> bool:
    missed = (
        select(RoundNote.id)
        .join(ReviewRound, ReviewRound.id == RoundNote.round_id)
        .where(
            RoundNote.note_id == note.id,
            RoundNote.analysis_id == note.current_analysis_id,
            or_(RoundNote.result == CHANGED, ReviewRound.status == ENDED),
        )
    )
    return bool(await db.scalar(select(exists(missed))))


async def leave_if_moved(db: AsyncSession, note: Note) -> None:
    found = await live_membership(db, note.id)
    if found is None:
        return
    member, round_ = found
    if note.status == "ready" and note.sampleable and note.level_group == round_.level_group:
        return
    await release(db, member, await locked_round(db, round_.id), changed=member.sampled and member.result is None)


async def on_approved(db: AsyncSession, note: Note, *, agreed: bool) -> None:
    found = await live_membership(db, note.id)
    if found is None:
        return
    member, round_ = found
    round_ = await locked_round(db, round_.id)
    if member.sampled and member.result is None:
        member.result = AGREED if agreed else CHANGED
    if round_.status == APPROVABLE and member.result != CHANGED:
        member.released_at = utcnow()
        return
    await release(db, member, round_, changed=False)


async def release(db: AsyncSession, member: RoundNote, round_: ReviewRound, *, changed: bool) -> None:
    member.released_at = utcnow()
    if changed:
        member.result = CHANGED
    await db.flush()
    await advance(db, round_)


async def advance(db: AsyncSession, round_: ReviewRound) -> None:
    if round_.status not in OPEN_ROUND_STATUSES:
        return
    members = list(await db.scalars(select(RoundNote).where(RoundNote.round_id == round_.id)))
    sampled = [member for member in members if member.sampled]
    if any(member.result is None and member.released_at is None for member in sampled):
        round_.status = CHECKING
        return
    misses = sum(member.result == CHANGED for member in sampled)
    if misses == 0 or passes(len(sampled), misses, round_.pass_percent):
        round_.status = APPROVABLE
    elif _can_recover(round_, members, len(sampled), misses) and await _widen(db, round_, members, len(sampled)):
        round_.status = CHECKING
    else:
        await _end(db, round_, members)


def _can_recover(round_: ReviewRound, members: list[RoundNote], count: int, misses: int) -> bool:
    rest = sum(1 for member in members if not member.sampled and member.released_at is None)
    more = min(count, rest)
    return not round_.widened and more > 0 and passes(count + more, misses, round_.pass_percent)


async def _end(db: AsyncSession, round_: ReviewRound, members: list[RoundNote]) -> None:
    now = utcnow()
    for member in members:
        if member.released_at is None:
            member.released_at = now
            (await db.get_one(Note, member.note_id)).sampleable = False
    round_.status = ENDED


async def _widen(db: AsyncSession, round_: ReviewRound, members: list[RoundNote], count: int) -> bool:
    round_.widened = True
    rest = sorted((member for member in members if not member.sampled and member.released_at is None), key=_by_note)
    chosen = random.Random(round_.seed + WIDEN_SEED_OFFSET).sample(rest, min(count, len(rest)))
    for member in chosen:
        member.sampled = True
    await assign_samples(db, round_, [member.note_id for member in chosen], fallback=round_.drawn_by)
    return bool(chosen)


async def assign_samples(db: AsyncSession, round_: ReviewRound, note_ids: list[str], *, fallback: str | None) -> None:
    coders = list(
        await db.scalars(
            select(PracticeMembership.user_id)
            .where(
                PracticeMembership.practice_id == round_.practice_id,
                PracticeMembership.role == CODER_ROLE,
                PracticeMembership.status == "active",
                PracticeMembership.ended_at.is_(None),
            )
            .order_by(PracticeMembership.user_id)
        )
    )
    people = coders or ([fallback] if fallback else [])
    if not people:
        return
    for index, note_id in enumerate(sorted(note_ids)):
        note = await db.get_one(Note, note_id)
        if note.assigned_to is None:
            note.assigned_to = people[(round_.seed + index) % len(people)]


def _by_note(member: RoundNote) -> str:
    return member.note_id
