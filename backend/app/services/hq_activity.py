from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import ColumnElement, Select, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.text_search import LIKE_ESCAPE, contains_pattern
from app.models import Activity, Practice
from app.services.worklists import count_of

__all__ = ["ACTIVITY_EXPORT_PAGE", "ACTIVITY_PAGE", "ActivityFilter", "ActivityPage", "activity"]

ACTIVITY_PAGE = 100
ACTIVITY_EXPORT_PAGE = 5000


@dataclass(frozen=True)
class ActivityFilter:
    practice_id: str | None = None
    action: str | None = None
    search: str | None = None


@dataclass(frozen=True)
class ActivityPage:
    rows: list[Activity]
    total: int
    actions: list[str]


def _mentions(term: str) -> ColumnElement[bool]:
    pattern = contains_pattern(term)
    named = select(Practice.id).where(Practice.name.ilike(pattern, escape=LIKE_ESCAPE))
    return or_(
        Activity.actor_name.ilike(pattern, escape=LIKE_ESCAPE),
        Activity.action.ilike(pattern, escape=LIKE_ESCAPE),
        Activity.detail.ilike(pattern, escape=LIKE_ESCAPE),
        Activity.practice_id.in_(named),
    )


def _filtered(chosen: ActivityFilter) -> Select[tuple[Activity]]:
    query = select(Activity)
    if chosen.practice_id:
        query = query.where(Activity.practice_id == chosen.practice_id)
    if chosen.action:
        query = query.where(Activity.action == chosen.action)
    term = (chosen.search or "").strip()
    return query.where(_mentions(term)) if term else query


async def activity(
    db: AsyncSession, chosen: ActivityFilter, *, offset: int, limit: int = ACTIVITY_PAGE
) -> ActivityPage:
    query = _filtered(chosen)
    rows = await db.scalars(query.order_by(Activity.created_at.desc(), Activity.id).offset(offset).limit(limit))
    actions = await db.scalars(select(Activity.action).distinct().order_by(Activity.action))
    return ActivityPage(list(rows.all()), await count_of(db, query), list(actions.all()))
