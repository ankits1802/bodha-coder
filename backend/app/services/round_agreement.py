from __future__ import annotations

from collections import Counter
from datetime import date
from typing import Any

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.calendar import day_bounds, day_range, today_in
from app.core.deps import Actor
from app.core.statistics import wilson
from app.models.review_rounds import AGREED, CHANGED, SAMPLED_GROUPS, ReviewRound, RoundNote
from app.services.round_members import departed_samples, round_scope

__all__ = ["DEFAULT_DAYS", "MAX_DAYS", "group_agreement", "round_agreement"]

DEFAULT_DAYS = 90
MAX_DAYS = 366


async def round_agreement(db: AsyncSession, actor: Actor, start: date | None, end: date | None) -> dict[str, Any]:
    first, last = day_range(start, end, today_in(actor.zone), default_days=DEFAULT_DAYS, max_days=MAX_DAYS)
    since, until = day_bounds(first, actor.zone)[0], day_bounds(last, actor.zone)[1]
    drawn = (
        ReviewRound.practice_id == actor.practice_id,
        round_scope(None),
        ReviewRound.created_at >= since,
        ReviewRound.created_at < until,
    )
    rows = await db.execute(
        select(
            ReviewRound.level_group,
            func.count(func.distinct(ReviewRound.id)),
            func.count(RoundNote.id).filter(RoundNote.result == AGREED),
            func.count(RoundNote.id).filter(RoundNote.result == CHANGED),
        )
        .outerjoin(RoundNote, (RoundNote.round_id == ReviewRound.id) & RoundNote.sampled)
        .where(*drawn)
        .group_by(ReviewRound.level_group)
    )
    left = await _departed_by_group(db, drawn)
    found = {group: (rounds, right - left[group], wrong + left[group]) for group, rounds, right, wrong in rows.all()}
    return {
        "from": first.isoformat(),
        "to": last.isoformat(),
        "groups": [group_agreement(group, *found.get(group, (0, 0, 0))) for group in SAMPLED_GROUPS],
    }


async def _departed_by_group(db: AsyncSession, drawn: tuple[ColumnElement[bool], ...]) -> Counter[str]:
    rows = await db.execute(
        select(RoundNote, ReviewRound.level_group)
        .join(ReviewRound, ReviewRound.id == RoundNote.round_id)
        .where(*drawn, RoundNote.sampled.is_(True), RoundNote.result == AGREED)
    )
    right = rows.all()
    departed = await departed_samples(db, [member for member, _ in right])
    return Counter(group for member, group in right if member.id in departed)


def group_agreement(group: str, rounds: int, right: int, not_right: int) -> dict[str, Any]:
    checked = right + not_right
    return {
        "level_group": group,
        "rounds": rounds,
        "checked": checked,
        "right": right,
        "not_right": not_right,
        "agreement": wilson(right, checked).as_json(),
    }
