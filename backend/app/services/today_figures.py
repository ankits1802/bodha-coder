from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.calendar import week_bounds
from app.core.deps import Actor
from app.core.roles import ADMIN_ROLE
from app.models import VOIDED, Analysis, Note, Practice
from app.models.review_rounds import LEVEL_CORRECT, SAMPLED_GROUPS
from app.services.audit_guard import outside_audits
from app.services.review_rounds import percent_for
from app.services.round_members import samples_to_check
from app.services.worklists import long_wait_count

__all__ = ["FIRST_READING", "LevelShare", "first_read_between", "level_share", "sample_figures", "today_figures"]

FIRST_READING = 1
DECIMALS = 1


@dataclass(frozen=True)
class LevelShare:
    correct: int
    read: int

    @property
    def percent(self) -> str | None:
        if self.read <= 0:
            return None
        return f"{self.correct * 100 / self.read:.{DECIMALS}f}".removesuffix(".0")


def first_read_between(start: datetime, end: datetime | None) -> Select[tuple[str]]:
    query = select(Analysis.note_id).where(Analysis.revision == FIRST_READING, Analysis.finished_at >= start)
    return query if end is None else query.where(Analysis.finished_at < end)


async def level_share(db: AsyncSession, practice_id: str, *, start: datetime, end: datetime) -> LevelShare:
    read, correct = (
        await db.execute(
            select(func.count(), func.count().filter(Note.level_group == LEVEL_CORRECT)).where(
                Note.practice_id == practice_id,
                Note.status != VOIDED,
                Note.level_group.is_not(None),
                Note.id.in_(first_read_between(start, end)),
                outside_audits(),
            )
        )
    ).one()
    return LevelShare(correct=correct, read=read)


def sample_figures(practice: Practice, waiting: dict[str, int]) -> list[dict[str, Any]]:
    return [
        {"level_group": group, "waiting": waiting[group]}
        for group in SAMPLED_GROUPS
        if waiting[group] > 0 or percent_for(practice, group) > 0
    ]


async def today_figures(db: AsyncSession, actor: Actor, *, now: datetime) -> dict[str, Any]:
    practice = actor.own_practice
    samples = sample_figures(practice, await samples_to_check(db, practice.id))
    if actor.role != ADMIN_ROLE:
        return {"level_correct_week": None, "samples": samples, "long_wait": None}
    start, end = week_bounds(now, actor.zone)
    share = await level_share(db, practice.id, start=start, end=end)
    waits = await long_wait_count(db, practice.id, now=now)
    return {"level_correct_week": asdict(share), "samples": samples, "long_wait": waits}
