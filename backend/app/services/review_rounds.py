from __future__ import annotations

import random
import secrets
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from sqlalchemy import and_, exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.codes.em import em_ladder, is_em_code
from app.core.deps import Actor
from app.core.errors import Conflict, Invalid, NotFound
from app.models import Note, Practice, Provider, Suggestion, utcnow
from app.models.notes import SETTLED_STATUSES
from app.models.review_rounds import (
    AGREED,
    BILLED_LOWER,
    CHANGED,
    ENDED,
    OPEN_ROUND_STATUSES,
    SAMPLED_GROUPS,
    ReviewRound,
    RoundNote,
)
from app.services.audit_guard import in_scope
from app.services.audit_log import record_access, record_activity
from app.services.code_sets import latest_codes_for
from app.services.finding import VISIT_KIND
from app.services.level_doubt import DOUBT_KEYS, doubt_cap, doubt_signs, least_certain
from app.services.round_members import (
    advance,
    assign_samples,
    departed_samples,
    live_member,
    locked_round,
    reading_closed,
    release,
    round_scope,
)
from app.services.round_sampling import sample_size, stratified_sample

__all__ = [
    "NO_VISIT_CODE",
    "ROUND_DRAWN",
    "ROUND_PAGE",
    "Drawn",
    "check_sample",
    "draw_for_practice",
    "draw_round",
    "open_round",
    "percent_for",
    "round_for",
    "round_view",
    "waiting_count",
]

NO_VISIT_CODE = "none"
MAX_ROUND_NOTES = 2000
ROUND_PAGE = 200
NEW_PROVIDER_NOTES = 20
SEED_BITS = 62
ROUND_DRAWN = "review round drawn"
SAMPLING_OFF = "sampling is off for this group; approve the notes one by one"
ROUND_OPEN = "a round of this group is already open"
NOTHING_TO_SAMPLE = "no notes of this group are waiting to be sampled"
NOT_A_SAMPLE = "this note is not a sample waiting to be checked"
SAMPLE_MOVED = "this note is being read again or is no longer open for review; check it once it is ready"
CHECKED_DETAILS = {AGREED: "right", CHANGED: "not right"}


@dataclass(frozen=True)
class Drawn:
    round: ReviewRound
    sampled: int
    notes: int

    @property
    def detail(self) -> str:
        scope = f" in project {self.round.project_id}" if self.round.project_id else ""
        return f"{self.round.level_group}{scope}: {self.sampled} of {self.notes} at {self.round.percent}%"


def percent_for(practice: Practice, group: str) -> int:
    return practice.sample_percent_lower if group == BILLED_LOWER else practice.sample_percent_correct


async def open_round(
    db: AsyncSession, practice_id: str, group: str, *, project_id: str | None = None
) -> ReviewRound | None:
    return await db.scalar(
        select(ReviewRound).where(
            ReviewRound.practice_id == practice_id,
            round_scope(project_id),
            ReviewRound.level_group == group,
            ReviewRound.status.in_(OPEN_ROUND_STATUSES),
        )
    )


def _waiting(practice_id: str, group: str, project_id: str | None) -> list[Any]:
    live = exists().where(RoundNote.note_id == Note.id, RoundNote.released_at.is_(None))
    return [
        Note.practice_id == practice_id,
        in_scope(project_id),
        Note.status == "ready",
        Note.sampleable.is_(True),
        Note.level_group == group,
        ~live,
        ~reading_closed(Note.id, Note.current_analysis_id),
    ]


async def waiting_notes(db: AsyncSession, practice_id: str, group: str, project_id: str | None) -> list[str]:
    waiting = _waiting(practice_id, group, project_id)
    query = select(Note.id).where(*waiting).order_by(Note.due_at, Note.id).limit(MAX_ROUND_NOTES)
    return list(await db.scalars(query))


async def waiting_count(db: AsyncSession, practice_id: str, group: str, *, project_id: str | None = None) -> int:
    waiting = _waiting(practice_id, group, project_id)
    return await db.scalar(select(func.count()).select_from(Note).where(*waiting)) or 0


async def draw_round(db: AsyncSession, actor: Actor, group: str, *, project_id: str | None = None) -> ReviewRound:
    _check_group(group)
    practice = actor.own_practice
    drawn = await draw_for_practice(db, practice, group, drawn_by=actor.user.id, project_id=project_id)
    record_activity(db, actor, ROUND_DRAWN, practice_id=drawn.round.practice_id, detail=drawn.detail)
    await db.commit()
    return drawn.round


async def draw_for_practice(
    db: AsyncSession, practice: Practice, group: str, *, drawn_by: str | None, project_id: str | None = None
) -> Drawn:
    percent = percent_for(practice, group)
    if percent <= 0:
        raise Conflict(SAMPLING_OFF)
    if await open_round(db, practice.id, group, project_id=project_id) is not None:
        raise Conflict(ROUND_OPEN)
    note_ids = await waiting_notes(db, practice.id, group, project_id)
    if not note_ids:
        raise Conflict(NOTHING_TO_SAMPLE)
    round_ = await _new_round(db, practice, group, drawn_by=drawn_by, project_id=project_id)
    size = sample_size(len(note_ids), percent)
    by_code, rng = await _by_visit_code(db, note_ids), random.Random(round_.seed)
    sampled = set(stratified_sample(by_code, size, rng)) | await _risk_picks(db, by_code, rng)
    sampled |= await _doubt_picks(db, [note_id for note_id in note_ids if note_id not in sampled], size, rng)
    await _add_members(db, round_, note_ids, sampled)
    await assign_samples(db, round_, sorted(sampled), fallback=drawn_by)
    return Drawn(round_, len(sampled), len(note_ids))


async def check_sample(db: AsyncSession, actor: Actor, round_id: str, note_id: str, *, result: str) -> ReviewRound:
    if result not in CHECKED_DETAILS:
        raise Invalid(f"{result} is not a sample result")
    await round_for(db, actor, round_id)
    note = await db.get(Note, note_id, with_for_update=True, populate_existing=True)
    round_ = await locked_round(db, round_id)
    member = await live_member(db, round_id, note_id)
    if note is None or member is None or round_.status not in OPEN_ROUND_STATUSES:
        raise Conflict(NOT_A_SAMPLE)
    if not member.sampled or member.result is not None:
        raise Conflict(NOT_A_SAMPLE)
    if note.status != "ready" or note.current_analysis_id != member.analysis_id:
        raise Conflict(SAMPLE_MOVED)
    member.checked_by, member.checked_at = actor.user.id, utcnow()
    if result == AGREED:
        member.result = AGREED
        await advance(db, round_)
    else:
        note.sampleable = False
        await release(db, member, round_, result=CHANGED)
    record_access(db, actor, "sample checked", note_id=note_id, detail=CHECKED_DETAILS[result])
    await db.commit()
    return round_


async def round_for(db: AsyncSession, actor: Actor, round_id: str) -> ReviewRound:
    round_ = await db.get(ReviewRound, round_id)
    if round_ is None or round_.practice_id != actor.practice_id:
        raise NotFound("round not found")
    return round_


async def round_view(db: AsyncSession, actor: Actor, group: str, *, project_id: str | None = None) -> dict[str, Any]:
    _check_group(group)
    practice = actor.own_practice
    round_ = await open_round(db, practice.id, group, project_id=project_id)
    return {
        "level_group": group,
        "project_id": project_id,
        "percent": percent_for(practice, group),
        "waiting": await waiting_count(db, practice.id, group, project_id=project_id),
        "round": await _round_detail(db, round_) if round_ else None,
        "ended": round_ is None and await _last_ended(db, practice.id, group, project_id),
    }


def _check_group(group: str) -> None:
    if group not in SAMPLED_GROUPS:
        raise NotFound("no such group")


async def _new_round(
    db: AsyncSession, practice: Practice, group: str, *, drawn_by: str | None, project_id: str | None
) -> ReviewRound:
    round_ = ReviewRound(
        practice_id=practice.id,
        project_id=project_id,
        level_group=group,
        percent=percent_for(practice, group),
        pass_percent=practice.sample_pass_percent,
        seed=secrets.randbits(SEED_BITS),
        drawn_by=drawn_by,
    )
    db.add(round_)
    try:
        await db.flush()
    except IntegrityError as error:
        await db.rollback()
        raise Conflict(ROUND_OPEN) from error
    return round_


async def _add_members(db: AsyncSession, round_: ReviewRound, note_ids: list[str], sampled: set[str]) -> None:
    readings = dict((await db.execute(select(Note.id, Note.current_analysis_id).where(Note.id.in_(note_ids)))).all())
    for note_id in note_ids:
        member = RoundNote(round_id=round_.id, practice_id=round_.practice_id, note_id=note_id)
        member.sampled, member.analysis_id = note_id in sampled, readings.get(note_id)
        db.add(member)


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


async def _doubt_picks(db: AsyncSession, candidates: list[str], size: int, rng: random.Random) -> set[str]:
    if not candidates:
        return set()
    visit = and_(Suggestion.analysis_id == Note.current_analysis_id, Suggestion.kind == VISIT_KIND)
    rows = await db.execute(
        select(Note.id, Suggestion.code_after, *(Suggestion.detail[key] for key in DOUBT_KEYS))
        .join(Suggestion, visit)
        .where(Note.id.in_(candidates))
    )
    doubts = {
        note_id: len(doubt_signs(dict(zip(DOUBT_KEYS, values, strict=True)), code))
        for note_id, code, *values in rows.all()
    }
    return set(least_certain(doubts, doubt_cap(size), rng))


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


async def _by_visit_code(db: AsyncSession, note_ids: list[str]) -> dict[str, list[str]]:
    billed = await latest_codes_for(db, "billed", note_ids)
    grouped: dict[str, list[str]] = defaultdict(list)
    for note_id in note_ids:
        codes = billed.get(note_id, ())
        visit = next((code.code for code in codes if code.type == "CPT" and is_em_code(code.code)), NO_VISIT_CODE)
        grouped[visit].append(note_id)
    return dict(grouped)


async def _last_ended(db: AsyncSession, practice_id: str, group: str, project_id: str | None) -> bool:
    last = await db.scalar(
        select(ReviewRound.status)
        .where(ReviewRound.practice_id == practice_id, round_scope(project_id), ReviewRound.level_group == group)
        .order_by(ReviewRound.created_at.desc())
        .limit(1)
    )
    return last == ENDED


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
    samples = [(member, note, provider) for member, note, provider in members if member.sampled]
    departed = await departed_samples(db, [member for member, _, _ in samples])
    return {
        "id": round_.id,
        "status": round_.status,
        "widened": round_.widened,
        "notes": len(live),
        "next_page": min(len(live), ROUND_PAGE),
        "samples": [_sample(*sample, departed=sample[0].id in departed) for sample in samples],
    }


def _sample(member: RoundNote, note: Note, provider: str, *, departed: bool) -> dict[str, Any]:
    return {
        "note_id": note.id,
        "patient_name": note.patient_name,
        "provider_name": provider,
        "service_date": note.service_date.isoformat(),
        "assigned_to": note.assigned_to,
        "result": CHANGED if departed else member.result,
    }
