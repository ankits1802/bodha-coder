from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.contracts import ModelReply
from app.core.deps import ACTIVE_PRACTICE_STATUSES
from app.core.model_prices import PriceBook
from app.models import Practice, utcnow
from app.models.rule_answers import AuditRuleCheck
from app.models.source_files import SourceRead
from app.services.job_control import QUEUED, RUNNING, retry_delay

__all__ = [
    "FAILED",
    "JOB_ERROR_LENGTH",
    "JobClaim",
    "JobFailure",
    "add_job_spend",
    "claim_job",
    "fail_job",
    "hand_back_job",
    "job_still_claimed",
    "recover_stale_jobs",
]

FAILED = "failed"
JOB_ERROR_LENGTH = 300


@dataclass(frozen=True)
class JobClaim:
    job_id: str
    attempts: int
    started_at: datetime | None


@dataclass(frozen=True)
class JobFailure:
    reason: str
    retry_in: timedelta | None
    postpone_by: timedelta | None
    spent: tuple[ModelReply, ...]
    most_postpones: int


async def claim_job[Job: (AuditRuleCheck, SourceRead)](db: AsyncSession, kind: type[Job]) -> Job | None:
    job = await _first_free(db, kind, await _fair_jobs(db, kind)) or await db.scalar(
        _claimable(kind).order_by(kind.requested_at, kind.id).limit(1)
    )
    if job is None:
        return None
    job.status, job.started_at, job.attempts = RUNNING, utcnow(), job.attempts + 1
    await db.commit()
    return job


def _waiting(kind: type[AuditRuleCheck] | type[SourceRead]) -> tuple[Any, ...]:
    return (kind.status == QUEUED, kind.requested_at <= utcnow(), Practice.status.in_(ACTIVE_PRACTICE_STATUSES))


def _claimable[Job: (AuditRuleCheck, SourceRead)](kind: type[Job]) -> Select[tuple[Job]]:
    return (
        select(kind)
        .join(Practice, Practice.id == kind.practice_id)
        .where(*_waiting(kind))
        .with_for_update(skip_locked=True, of=kind)
    )


async def _fair_jobs(db: AsyncSession, kind: type[AuditRuleCheck] | type[SourceRead]) -> list[str]:
    running = (
        select(kind.practice_id, func.count().label("running"))
        .where(kind.status == RUNNING)
        .group_by(kind.practice_id)
        .subquery()
    )
    oldest = (
        select(kind.id, kind.requested_at, kind.practice_id)
        .join(Practice, Practice.id == kind.practice_id)
        .where(*_waiting(kind))
        .ext(distinct_on(kind.practice_id))
        .order_by(kind.practice_id, kind.requested_at, kind.id)
        .subquery()
    )
    rows = await db.scalars(
        select(oldest.c.id)
        .outerjoin(running, running.c.practice_id == oldest.c.practice_id)
        .order_by(func.coalesce(running.c.running, 0), oldest.c.requested_at, oldest.c.id)
    )
    return list(rows.all())


async def _first_free[Job: (AuditRuleCheck, SourceRead)](
    db: AsyncSession, kind: type[Job], job_ids: list[str]
) -> Job | None:
    for job_id in job_ids:
        found = await db.scalar(_claimable(kind).where(kind.id == job_id))
        if found is not None:
            return found
    return None


def add_job_spend(job: AuditRuleCheck | SourceRead, replies: Sequence[ModelReply], prices: PriceBook) -> None:
    if not replies:
        return
    job.model = replies[-1].model
    job.input_tokens = (job.input_tokens or 0) + sum(reply.input_tokens for reply in replies)
    job.output_tokens = (job.output_tokens or 0) + sum(reply.output_tokens for reply in replies)
    costing = prices.costing(replies)
    if costing is not None:
        job.cost_microusd = (job.cost_microusd or 0) + costing.microusd
        job.price_snapshot = {**(job.price_snapshot or {}), **costing.snapshot}


async def job_still_claimed(
    db: AsyncSession, kind: type[AuditRuleCheck] | type[SourceRead], job_id: str, claimed_at: datetime | None
) -> bool:
    query = select(kind.status, kind.started_at).where(kind.id == job_id)
    status, started_at = (await db.execute(query.with_for_update())).one()
    return status == RUNNING and started_at == claimed_at


async def fail_job[Job: (AuditRuleCheck, SourceRead)](
    db: AsyncSession, kind: type[Job], claim: JobClaim, failure: JobFailure, prices: PriceBook
) -> Job | None:
    if not await job_still_claimed(db, kind, claim.job_id, claim.started_at):
        await db.rollback()
        return None
    job = await db.get_one(kind, claim.job_id, populate_existing=True)
    add_job_spend(job, failure.spent, prices)
    if failure.postpone_by is not None and job.refusals + 1 < failure.most_postpones:
        job.refusals, job.attempts = job.refusals + 1, max(0, job.attempts - 1)
        _end_attempt(job, failure.reason, failure.postpone_by)
    else:
        _end_attempt(job, failure.reason, failure.retry_in)
    return job


def _end_attempt(job: AuditRuleCheck | SourceRead, reason: str, retry_in: timedelta | None) -> None:
    job.error = reason[:JOB_ERROR_LENGTH]
    if retry_in is None:
        job.status, job.finished_at = FAILED, utcnow()
        return
    job.status, job.started_at, job.requested_at = QUEUED, None, utcnow() + retry_in


async def hand_back_job(
    db: AsyncSession,
    kind: type[AuditRuleCheck] | type[SourceRead],
    claim: JobClaim,
    *,
    spent: Sequence[ModelReply],
    prices: PriceBook,
) -> None:
    job = await db.get(kind, claim.job_id, with_for_update=True, populate_existing=True)
    if job is None or job.status != RUNNING or job.started_at != claim.started_at:
        return
    add_job_spend(job, spent, prices)
    job.status, job.started_at, job.requested_at = QUEUED, None, utcnow()
    job.attempts = max(0, job.attempts - 1)
    await db.commit()


async def recover_stale_jobs[Job: (AuditRuleCheck, SourceRead)](
    db: AsyncSession, kind: type[Job], reason: str, *, older_than: timedelta, max_attempts: int
) -> list[Job]:
    stale = await db.scalars(
        select(kind)
        .where(kind.status == RUNNING, kind.started_at < utcnow() - older_than)
        .order_by(kind.started_at, kind.id)
        .with_for_update(skip_locked=True)
    )
    found = list(stale.all())
    for job in found:
        _end_attempt(job, reason, retry_delay(job.attempts, max_attempts))
    return found
