from __future__ import annotations

import random
import secrets
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from sqlalchemy import exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.messenger import Messenger
from app.adapters.seal_keys import RecordSigner
from app.codes.em import em_ladder, is_em_code
from app.core.deps import Actor
from app.core.errors import Conflict, NotFound
from app.models import (
    Note,
    Practice,
    Provider,
    utcnow,
)
from app.models.review_rounds import (
    AGREED,
    APPROVABLE,
    APPROVED,
    BILLED_LOWER,
    OPEN_ROUND_STATUSES,
    SAMPLED_GROUPS,
    ReviewRound,
    RoundNote,
)
from app.services.approval import approve
from app.services.audit_log import record_access, record_activity
from app.services.code_sets import latest_codes_for
from app.services.review_actions import new_decision
from app.services.round_members import advance, assign_samples, live_membership, release
from app.services.round_sampling import sample_size, stratified_sample

__all__ = [
    "NO_VISIT_CODE",
    "RoundOutcome",
    "approve_round",
    "check_sample",
    "draw_round",
    "open_round",
    "round_view",
]

NO_VISIT_CODE = "none"
NEW_PROVIDER_NOTES = 20
SETTLED_STATUSES = ("approved", "exported")
VISIT_KEY = "em"
SAMPLING_OFF = "sampling is off for this group; approve the notes one by one"
ROUND_OPEN = "a round of this group is already open"
NOTHING_TO_SAMPLE = "no notes of this group are waiting to be sampled"
NOT_APPROVABLE = "check every sampled note before approving the round"


@dataclass(frozen=True)
class RoundOutcome:
    approved: list[str]
    skipped: list[str]


def percent_for(practice: Practice, group: str) -> int:
    return practice.sample_percent_lower if group == BILLED_LOWER else practice.sample_percent_correct


async def open_round(db: AsyncSession, practice_id: str, group: str) -> ReviewRound | None:
    return await db.scalar(
        select(ReviewRound).where(
            ReviewRound.practice_id == practice_id,
            ReviewRound.level_group == group,
            ReviewRound.status.in_(OPEN_ROUND_STATUSES),
        )
    )


async def waiting_notes(db: AsyncSession, practice_id: str, group: str) -> list[str]:
    live = exists().where(RoundNote.note_id == Note.id, RoundNote.released_at.is_(None))
    rows = await db.scalars(
        select(Note.id).where(
            Note.practice_id == practice_id,
            Note.status == "ready",
            Note.sampleable.is_(True),
            Note.level_group == group,
            ~live,
        )
    )
    return list(rows)


async def draw_round(db: AsyncSession, actor: Actor, group: str) -> ReviewRound:
    if group not in SAMPLED_GROUPS:
        raise NotFound("no such group")
    practice = actor.own_practice
    percent = percent_for(practice, group)
    if percent <= 0:
        raise Conflict(SAMPLING_OFF)
    if await open_round(db, practice.id, group) is not None:
        raise Conflict(ROUND_OPEN)
    note_ids = await waiting_notes(db, practice.id, group)
    if not note_ids:
        raise Conflict(NOTHING_TO_SAMPLE)
    seed = secrets.randbits(62)
    round_ = ReviewRound(
        practice_id=practice.id,
        level_group=group,
        percent=percent,
        pass_percent=practice.sample_pass_percent,
        seed=seed,
        drawn_by=actor.user.id,
    )
    db.add(round_)
    await db.flush()
    size = sample_size(len(note_ids), percent)
    by_code, rng = await _by_visit_code(db, note_ids), random.Random(seed)
    sampled = set(stratified_sample(by_code, size, rng)) | await _risk_picks(db, by_code, rng)
    for note_id in note_ids:
        db.add(RoundNote(round_id=round_.id, practice_id=practice.id, note_id=note_id, sampled=note_id in sampled))
    await assign_samples(db, round_, sorted(sampled), fallback=actor.user.id)
    detail = f"{group}: {len(sampled)} of {len(note_ids)} at {percent}%"
    record_activity(db, actor, "review round drawn", practice_id=practice.id, detail=detail)
    await db.commit()
    return round_


async def check_sample(db: AsyncSession, actor: Actor, round_id: str, note_id: str, *, agreed: bool) -> ReviewRound:
    round_ = await _round(db, actor, round_id)
    found = await live_membership(db, note_id)
    if found is None or found[1].id != round_.id or not found[0].sampled or found[0].result is not None:
        raise Conflict("this note is not a sample waiting to be checked")
    member = found[0]
    member.checked_by, member.checked_at = actor.user.id, utcnow()
    if agreed:
        member.result = AGREED
        await advance(db, round_)
    else:
        (await db.get_one(Note, note_id)).sampleable = False
        await release(db, member, round_, changed=True)
    record_access(db, actor, "sample checked", note_id=note_id, detail="right" if agreed else "not right")
    await db.commit()
    return round_


async def approve_round(
    db: AsyncSession, messenger: Messenger, signer: RecordSigner, actor: Actor, round_id: str
) -> RoundOutcome:
    round_ = await _round(db, actor, round_id)
    if round_.status != APPROVABLE:
        raise Conflict(NOT_APPROVABLE)
    members = list(
        await db.scalars(select(RoundNote).where(RoundNote.round_id == round_.id, RoundNote.released_at.is_(None)))
    )
    raise_level = round_.level_group == BILLED_LOWER and actor.own_practice.ask_raise_approval
    approved, skipped = [], []
    for note_id in sorted(member.note_id for member in members):
        if await _approve_member(db, messenger, signer, actor, note_id, raise_level=raise_level):
            approved.append(note_id)
        else:
            skipped.append(note_id)
    round_.status, round_.approved_by, round_.approved_at = APPROVED, actor.user.id, utcnow()
    detail = f"{round_.level_group}: {len(approved)} approved, {len(skipped)} left for review"
    record_activity(db, actor, "review round approved", practice_id=round_.practice_id, detail=detail)
    await db.commit()
    return RoundOutcome(approved, skipped)


async def _approve_member(
    db: AsyncSession, messenger: Messenger, signer: RecordSigner, actor: Actor, note_id: str, *, raise_level: bool
) -> bool:
    note = await db.get_one(Note, note_id)
    if note.status != "ready" or not note.sampleable:
        return False
    if raise_level:
        db.add(new_decision(note, actor, VISIT_KEY, "accept", None))
        await db.flush()
    await approve(db, messenger, signer, actor, note.id)
    return True


async def _risk_picks(db: AsyncSession, by_code: dict[str, list[str]], rng: random.Random) -> set[str]:
    picks = {rng.choice(sorted(notes)) for code, notes in sorted(by_code.items()) if _is_top_level(code)}
    note_ids = [note_id for notes in by_code.values() for note_id in notes]
    rows = await db.execute(select(Note.id, Note.provider_id).where(Note.id.in_(note_ids)))
    by_provider: dict[str, list[str]] = defaultdict(list)
    for note_id, provider_id in rows.all():
        by_provider[provider_id].append(note_id)
    seasoned = await _seasoned_providers(db, list(by_provider))
    return picks | {
        rng.choice(sorted(notes)) for provider, notes in sorted(by_provider.items()) if provider not in seasoned
    }


def _is_top_level(code: str) -> bool:
    ladder = em_ladder(code)
    return bool(ladder) and ladder[-1][0] == code


async def _seasoned_providers(db: AsyncSession, provider_ids: list[str]) -> set[str]:
    rows = await db.execute(
        select(Note.provider_id)
        .where(Note.provider_id.in_(provider_ids), Note.status.in_(SETTLED_STATUSES))
        .group_by(Note.provider_id)
        .having(func.count() >= NEW_PROVIDER_NOTES)
    )
    return set(rows.scalars().all())


async def _round(db: AsyncSession, actor: Actor, round_id: str) -> ReviewRound:
    round_ = await db.get(ReviewRound, round_id)
    if round_ is None or round_.practice_id != actor.practice_id:
        raise NotFound("round not found")
    return round_


async def _by_visit_code(db: AsyncSession, note_ids: list[str]) -> dict[str, list[str]]:
    billed = await latest_codes_for(db, "billed", note_ids)
    grouped: dict[str, list[str]] = defaultdict(list)
    for note_id in note_ids:
        codes = billed.get(note_id, ())
        visit = next((code.code for code in codes if code.type == "CPT" and is_em_code(code.code)), NO_VISIT_CODE)
        grouped[visit].append(note_id)
    return dict(grouped)


async def round_view(db: AsyncSession, actor: Actor, group: str) -> dict[str, Any]:
    if group not in SAMPLED_GROUPS:
        raise NotFound("no such group")
    practice = actor.own_practice
    round_ = await open_round(db, practice.id, group)
    return {
        "level_group": group,
        "percent": percent_for(practice, group),
        "waiting": len(await waiting_notes(db, practice.id, group)),
        "round": await _round_detail(db, round_) if round_ else None,
    }


async def _round_detail(db: AsyncSession, round_: ReviewRound) -> dict[str, Any]:
    rows = await db.execute(
        select(RoundNote, Note, Provider.name)
        .join(Note, Note.id == RoundNote.note_id)
        .join(Provider, Provider.id == Note.provider_id)
        .where(RoundNote.round_id == round_.id)
        .order_by(Note.service_date, Note.id)
    )
    members = rows.all()
    live = [member for member, _, _ in members if member.released_at is None]
    return {
        "id": round_.id,
        "status": round_.status,
        "widened": round_.widened,
        "notes": len(live),
        "samples": [_sample(member, note, provider) for member, note, provider in members if member.sampled],
    }


def _sample(member: RoundNote, note: Note, provider: str) -> dict[str, Any]:
    return {
        "note_id": note.id,
        "patient_name": note.patient_name,
        "provider_name": provider,
        "service_date": note.service_date.isoformat(),
        "assigned_to": note.assigned_to,
        "result": member.result,
    }
