from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.calendar import zone_named
from app.core.deps import ACTIVE_PRACTICE_STATUSES
from app.core.errors import Conflict, Invalid
from app.models import Practice
from app.models.review_rounds import SAMPLED_GROUPS, ReviewRound
from app.services.audit_log import record_activity
from app.services.review_rounds import ROUND_DRAWN, draw_for_practice, open_round, percent_for, waiting_count
from app.services.round_members import round_scope
from app.services.round_sampling import MIN_SAMPLE

__all__ = ["DRAW_TIME", "DRAW_WINDOW", "DRAWN_AUTOMATICALLY", "draw_daily_rounds"]

DRAW_TIME = time(7)
DRAW_WINDOW = timedelta(hours=1)
DRAWN_AUTOMATICALLY = "drawn automatically"
logger = logging.getLogger("bodha.rounds")


@dataclass(frozen=True)
class DueDraw:
    practice_id: str
    group: str
    day_start: datetime


async def draw_daily_rounds(db: AsyncSession, now: datetime) -> int:
    if now.tzinfo is None:
        raise ValueError("now needs a time zone")
    drawn = 0
    for practice_id, day_start in await _due_practices(db, now):
        for group in SAMPLED_GROUPS:
            drawn += await _draw_for_one(db, DueDraw(practice_id, group, day_start))
    return drawn


async def _draw_for_one(db: AsyncSession, due: DueDraw) -> int:
    try:
        return await _draw_once(db, due)
    except Exception:
        await db.rollback()
        logger.exception("daily round for practice %s, %s not drawn", due.practice_id, due.group)
        return 0


async def _due_practices(db: AsyncSession, now: datetime) -> list[tuple[str, datetime]]:
    rows = await db.execute(
        select(Practice.id, Practice.time_zone)
        .where(Practice.status.in_(ACTIVE_PRACTICE_STATUSES))
        .order_by(Practice.created_at)
    )
    due: list[tuple[str, datetime]] = []
    for practice_id, zone in rows.all():
        try:
            local = now.astimezone(zone_named(zone))
        except Invalid:
            logger.warning("practice %s has an unreadable time zone; no daily round", practice_id)
            continue
        draw_at = datetime.combine(local.date(), DRAW_TIME, local.tzinfo)
        if draw_at <= local < draw_at + DRAW_WINDOW:
            due.append((practice_id, datetime.combine(local.date(), time(0), local.tzinfo)))
    return due


async def _draw_once(db: AsyncSession, due: DueDraw) -> int:
    practice = await db.get_one(Practice, due.practice_id, populate_existing=True)
    if not await _wanted(db, practice, due):
        await db.commit()
        return 0
    try:
        drawn = await draw_for_practice(db, practice, due.group, drawn_by=None)
    except Conflict:
        await db.rollback()
        return 0
    detail = f"{drawn.detail}, {DRAWN_AUTOMATICALLY}"
    record_activity(db, None, ROUND_DRAWN, practice_id=due.practice_id, detail=detail)
    await db.commit()
    return 1


async def _wanted(db: AsyncSession, practice: Practice, due: DueDraw) -> bool:
    lock = func.pg_try_advisory_xact_lock(func.hashtextextended(f"daily-round:{practice.id}:{due.group}", 0))
    if not await db.scalar(select(lock)):
        return False
    if percent_for(practice, due.group) <= 0 or await open_round(db, practice.id, due.group) is not None:
        return False
    drawn_today = await db.scalar(
        select(ReviewRound.id)
        .where(
            ReviewRound.practice_id == practice.id,
            round_scope(None),
            ReviewRound.level_group == due.group,
            ReviewRound.drawn_by.is_(None),
            ReviewRound.created_at >= due.day_start,
        )
        .limit(1)
    )
    return drawn_today is None and await waiting_count(db, practice.id, due.group) >= MIN_SAMPLE
