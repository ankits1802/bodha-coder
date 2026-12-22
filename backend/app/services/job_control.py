from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import ColumnElement, Select, func, select, update
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.exc import DBAPIError
from sqlalchemy.exc import TimeoutError as PoolTimeout
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.pdf_text import DocumentUnreadable
from app.ai.contracts import ModelReply
from app.ai.errors import ModelRefused, ModelRequestRejected, ModelUnavailable
from app.codes.em import VisitRulesUnavailable
from app.codes.icd import IcdReleaseUnavailable
from app.core.config import MEGABYTE
from app.core.db import is_lock_conflict
from app.core.deps import ACTIVE_PRACTICE_STATUSES
from app.core.errors import Unavailable
from app.core.model_prices import PriceBook
from app.models import Analysis, AnalysisFailure, Note, Practice, utcnow
from app.services.model_spend import add_unfinished_spend

__all__ = [
    "LARGE_READS_AT_ONCE",
    "LARGE_READ_BYTES",
    "LOCK_CONFLICT_REASON",
    "PERMANENT_FAILURES",
    "POOL_BUSY_REASON",
    "QUEUED",
    "QUOTA_GIVEN_UP",
    "RATE_LIMIT_BASE",
    "RATE_LIMIT_CAP",
    "RETRY_DELAYS",
    "RUNNING",
    "STORAGE_REASON",
    "TIMED_OUT_REASON",
    "UNEXPECTED_REASON",
    "fair_candidates",
    "failure_reason",
    "first_claimable",
    "queue_counts",
    "quota_given_up",
    "rate_limit_delay",
    "regular_first",
    "requeue_interrupted",
    "retry_delay",
]

QUEUED, RUNNING = "queued", "running"
PERMANENT_FAILURES = (
    DocumentUnreadable,
    ModelRefused,
    ModelRequestRejected,
    IcdReleaseUnavailable,
    VisitRulesUnavailable,
)
QUOTA_GIVEN_UP = "The model's quota kept refusing this read; read it again once the quota allows."
LOCK_CONFLICT_REASON = "Another change to this visit was being saved at the same moment."
POOL_BUSY_REASON = "The database had no free connection for this read; it is read again."
TIMED_OUT_REASON = "Reading this note took too long."
STORAGE_REASON = "A storage or network error stopped the read."
UNEXPECTED_REASON = "Something went wrong while reading this note"
RETRY_DELAYS = (timedelta(seconds=30), timedelta(minutes=2), timedelta(minutes=10))
RATE_LIMIT_BASE = timedelta(seconds=60)
RATE_LIMIT_CAP = timedelta(minutes=15)
RATE_LIMIT_DOUBLINGS = 4
LARGE_READ_BYTES = 10 * MEGABYTE
LARGE_READS_AT_ONCE = 2


def failure_reason(error: Exception) -> str:
    if isinstance(error, DBAPIError) and is_lock_conflict(error):
        return LOCK_CONFLICT_REASON
    if isinstance(error, PoolTimeout):
        return POOL_BUSY_REASON
    if isinstance(error, TimeoutError):
        return TIMED_OUT_REASON
    if isinstance(error, PERMANENT_FAILURES + (ModelUnavailable,)) and str(error):
        return str(error)
    if isinstance(error, (OSError, Unavailable)):
        return STORAGE_REASON
    return f"{UNEXPECTED_REASON} ({type(error).__name__})."


def retry_delay(attempts: int, max_attempts: int) -> timedelta | None:
    if attempts >= max_attempts:
        return None
    return RETRY_DELAYS[min(attempts, len(RETRY_DELAYS)) - 1]


def rate_limit_delay(strikes: int, *, jitter: float) -> timedelta:
    if strikes < 1:
        raise ValueError(f"a rate-limit delay needs at least one strike, not {strikes}")
    if not 0 <= jitter <= 1:
        raise ValueError(f"jitter is a fraction from 0 to 1, not {jitter}")
    longest = min(RATE_LIMIT_CAP, RATE_LIMIT_BASE * 2 ** min(strikes - 1, RATE_LIMIT_DOUBLINGS))
    return longest * (0.5 + jitter / 2)


async def quota_given_up(db: AsyncSession, analysis: Analysis, *, refusals: int, hours: int) -> bool:
    count, first = (
        await db.execute(
            select(func.count(AnalysisFailure.id), func.min(AnalysisFailure.created_at)).where(
                AnalysisFailure.analysis_id == analysis.id
            )
        )
    ).one()
    return count + 1 >= refusals or (first is not None and utcnow() - first >= timedelta(hours=hours))


async def requeue_interrupted(
    db: AsyncSession,
    analysis_id: str,
    *,
    claimed_at: datetime | None,
    spent: Sequence[ModelReply],
    prices: PriceBook,
) -> None:
    analysis = await db.get(Analysis, analysis_id, with_for_update=True)
    if analysis is None or analysis.status != RUNNING or analysis.started_at != claimed_at:
        return
    analysis.status, analysis.started_at = QUEUED, None
    analysis.attempts, analysis.requested_at = max(0, analysis.attempts - 1), utcnow()
    await db.execute(update(Note).where(Note.id == analysis.note_id, Note.status == "reading").values(status="queued"))
    await add_unfinished_spend(db, analysis, spent, prices)
    await db.commit()


async def queue_counts(db: AsyncSession) -> tuple[int, int]:
    queued, running = (
        await db.execute(
            select(
                func.count().filter(*_waiting()),
                func.count().filter(Analysis.status == RUNNING),
            )
            .join(Note, Note.id == Analysis.note_id)
            .join(Practice, Practice.id == Note.practice_id)
            .where(Analysis.status.in_((QUEUED, RUNNING)))
        )
    ).one()
    return queued, running


def _waiting() -> tuple[ColumnElement[bool], ...]:
    return (
        Analysis.status == QUEUED,
        Analysis.requested_at <= utcnow(),
        Practice.status.in_(ACTIVE_PRACTICE_STATUSES),
    )


async def first_claimable(db: AsyncSession, largest: int | None) -> Analysis | None:
    for analysis_id in await fair_candidates(db):
        found = await db.scalar(_claimable(largest).where(Analysis.id == analysis_id))
        if found is not None:
            return found
    return await db.scalar(_claimable(largest).order_by(*regular_first()).limit(1))


def _claimable(largest: int | None) -> Select[tuple[Analysis]]:
    query = (
        select(Analysis)
        .join(Note, Note.id == Analysis.note_id)
        .join(Practice, Practice.id == Note.practice_id)
        .where(*_waiting())
        .with_for_update(skip_locked=True, of=[Analysis, Note])
    )
    return query if largest is None else query.where(Note.file_bytes <= largest)


def regular_first() -> tuple[ColumnElement[Any], ...]:
    return Note.project_id.is_not(None), Analysis.requested_at, Analysis.id


async def fair_candidates(db: AsyncSession) -> list[str]:
    running = (
        select(Note.practice_id, func.count().label("running"))
        .join(Analysis, Analysis.note_id == Note.id)
        .where(Analysis.status == RUNNING)
        .group_by(Note.practice_id)
        .subquery()
    )
    oldest = (
        select(Analysis.id, Analysis.requested_at, Note.practice_id)
        .join(Note, Note.id == Analysis.note_id)
        .join(Practice, Practice.id == Note.practice_id)
        .where(*_waiting())
        .ext(distinct_on(Note.practice_id))
        .order_by(Note.practice_id, *regular_first())
        .subquery()
    )
    rows = await db.scalars(
        select(oldest.c.id)
        .outerjoin(running, running.c.practice_id == oldest.c.practice_id)
        .order_by(func.coalesce(running.c.running, 0), oldest.c.requested_at, oldest.c.id)
    )
    return list(rows.all())
