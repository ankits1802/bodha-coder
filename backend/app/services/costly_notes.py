from __future__ import annotations

import logging
from datetime import date
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import COSTLY_NOTES_METRIC, log_counts
from app.core.model_prices import MICROUSD_PER_USD, usd_from_microusd
from app.models import Analysis, Note, Practice, Provider, utcnow
from app.services.expenditure import CONSUMED_TOKENS, SpendScope, month_to_date, range_bounds

__all__ = [
    "COSTLY_LIST_LIMIT",
    "COSTLY_LOGGER",
    "COSTLY_NOTE_CENTS",
    "COSTLY_NOTE_MICROUSD",
    "alert_if_costly",
    "costly_count",
    "costly_notes",
    "month_spend",
]

COSTLY_NOTE_CENTS = 20
CENTS_PER_USD = 100
COSTLY_NOTE_MICROUSD = COSTLY_NOTE_CENTS * MICROUSD_PER_USD // CENTS_PER_USD
COSTLY_LIST_LIMIT = 100
TOTAL_COST = func.coalesce(func.sum(Analysis.cost_microusd), 0)
COSTLY_LOGGER = "bodha.costly_notes"
logger = logging.getLogger(COSTLY_LOGGER)


async def costly_notes(db: AsyncSession, *, start: date, end: date, scope: SpendScope) -> dict[str, Any]:
    query = _costly(start, end, scope)
    rows = await db.execute(query.order_by(TOTAL_COST.desc(), Note.id).limit(COSTLY_LIST_LIMIT))
    return {
        "threshold_usd": usd_from_microusd(COSTLY_NOTE_MICROUSD),
        "total": await _count(db, query),
        "items": [_view(tuple(row)) for row in rows.all()],
    }


async def costly_count(db: AsyncSession, *, start: date, end: date) -> int:
    return await _count(db, _costly(start, end, SpendScope()))


async def month_spend(db: AsyncSession, today: date) -> dict[str, Any]:
    month = await month_to_date(db, today)
    return {**month, "costly_notes": await costly_count(db, start=today.replace(day=1), end=today)}


async def alert_if_costly(db: AsyncSession, note: Note, analysis: Analysis, *, added: int | None = None) -> None:
    spent = analysis.cost_microusd or 0
    others = int(await db.scalar(select(TOTAL_COST).where(Analysis.note_id == note.id, Analysis.id != analysis.id)))
    before = others + spent - (spent if added is None else added)
    if not before <= COSTLY_NOTE_MICROUSD < others + spent:
        return
    details = {"practice_id": note.practice_id, "analysis_id": analysis.id, "cost_microusd": others + spent}
    counts = {COSTLY_NOTES_METRIC: 1}
    log_counts(logger, "note passed the cost alert", counts, at=utcnow(), level=logging.WARNING, details=details)


def _costly(start: date, end: date, scope: SpendScope) -> Select[Any]:
    since, until = range_bounds(start, end)
    read_in_range = func.count(Analysis.id).filter(Analysis.finished_at >= since, Analysis.finished_at < until)
    query = (
        select(
            Note.id,
            Note.practice_id,
            Practice.name,
            Provider.name,
            func.count(Analysis.id).filter(CONSUMED_TOKENS),
            func.coalesce(func.sum(Analysis.input_tokens), 0),
            func.coalesce(func.sum(Analysis.output_tokens), 0),
            TOTAL_COST,
            func.max(Analysis.finished_at),
        )
        .select_from(Analysis)
        .join(Note, Note.id == Analysis.note_id)
        .join(Practice, Practice.id == Note.practice_id)
        .join(Provider, Provider.id == Note.provider_id)
        .group_by(Note.id, Note.practice_id, Practice.name, Provider.name)
        .having(TOTAL_COST > COSTLY_NOTE_MICROUSD, read_in_range > 0)
    )
    if scope.practice_id is not None:
        query = query.where(Note.practice_id == scope.practice_id)
    if scope.organization_id is not None:
        query = query.where(Practice.organization_id == scope.organization_id)
    return query


async def _count(db: AsyncSession, query: Select[Any]) -> int:
    return await db.scalar(select(func.count()).select_from(query.subquery())) or 0


def _view(values: tuple[Any, ...]) -> dict[str, Any]:
    note_id, practice_id, practice_name, provider_name, reads, input_tokens, output_tokens, cost, last = values
    return {
        "note_id": note_id,
        "practice_id": practice_id,
        "practice_name": practice_name,
        "provider_name": provider_name,
        "reads": int(reads),
        "input_tokens": int(input_tokens),
        "output_tokens": int(output_tokens),
        "cost_usd": usd_from_microusd(int(cost)),
        "last_read_at": last.isoformat() if last else None,
    }
