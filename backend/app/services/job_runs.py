from __future__ import annotations

import asyncio
import logging
import random
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from datetime import timedelta
from typing import Any, Protocol

from sqlalchemy.exc import DBAPIError
from sqlalchemy.exc import TimeoutError as PoolTimeout
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.contracts import ModelReply
from app.ai.errors import ModelRateLimited, ModelUnavailable, spent_replies
from app.ai.metering import MeteredClient
from app.core.config import Settings
from app.core.db import SessionFactory, is_lock_conflict
from app.core.errors import Unavailable
from app.core.model_prices import PriceBook
from app.services.analysis import AnalysisDeps
from app.services.claimed_jobs import JobClaim, JobFailure
from app.services.job_control import PERMANENT_FAILURES, failure_reason, rate_limit_delay, retry_delay

__all__ = [
    "POOL_BUSY_DELAY",
    "Failure",
    "JobKind",
    "RateLimitPause",
    "classify_failure",
    "give_back",
    "run_one_job",
]

logger = logging.getLogger("bodha.worker")
POOL_BUSY_DELAY = timedelta(seconds=30)


@dataclass
class RateLimitPause:
    strikes: int = 0
    until: float = 0.0
    clock: Callable[[], float] = time.monotonic

    def strike(self, jitter: float) -> timedelta:
        now = self.clock()
        if self.strikes == 0 or now >= self.until:
            self.strikes += 1
            self.until = max(self.until, now + rate_limit_delay(self.strikes, jitter=jitter).total_seconds())
        return timedelta(seconds=self.until - now)

    def clear(self) -> None:
        self.strikes = 0

    def remaining(self) -> float:
        return max(0.0, self.until - self.clock())


@dataclass(frozen=True)
class Failure:
    reason: str
    retry_in: timedelta | None
    postpone_by: timedelta | None = None
    quota: bool = False


class HandBack(Protocol):
    async def __call__(
        self, db: AsyncSession, claim: JobClaim, *, spent: tuple[ModelReply, ...], prices: PriceBook
    ) -> None: ...


@dataclass(frozen=True)
class JobKind:
    name: str
    claim: Callable[[AsyncSession], Awaitable[Any]]
    run: Callable[[AsyncSession, Any, AnalysisDeps], Awaitable[None]]
    fail: Callable[[AsyncSession, JobClaim, JobFailure, PriceBook], Awaitable[None]]
    hand_back: HandBack


def classify_failure(
    error: Exception, analysis_id: str, attempts: int, settings: Settings, *, pause: RateLimitPause
) -> Failure:
    reason = failure_reason(error)
    if isinstance(error, PERMANENT_FAILURES):
        return Failure(reason, None)
    if isinstance(error, ModelRateLimited):
        logger.warning("analysis %s met the model's quota; reads pause and it is read again", analysis_id)
        return Failure(reason, None, postpone_by=pause.strike(random.random()), quota=True)
    if isinstance(error, PoolTimeout):
        logger.warning("analysis %s found no free database connection; it is read again", analysis_id)
        return Failure(reason, None, postpone_by=POOL_BUSY_DELAY)
    if isinstance(error, (ModelUnavailable, Unavailable, TimeoutError, OSError)):
        return Failure(reason, retry_delay(attempts, settings.ai_max_attempts))
    if isinstance(error, DBAPIError):
        return Failure(reason, _database_retry(analysis_id, error, attempts, settings))
    logger.exception("analysis %s failed unexpectedly", analysis_id)
    return Failure(reason, None)


def _database_retry(analysis_id: str, error: DBAPIError, attempts: int, settings: Settings) -> timedelta | None:
    if is_lock_conflict(error):
        logger.warning("analysis %s met a lock held by another change; it is read again", analysis_id)
        return retry_delay(attempts, settings.ai_max_attempts)
    logger.exception("analysis %s failed unexpectedly", analysis_id)
    return None


async def give_back(db: AsyncSession, job: str, give_back: Callable[[AsyncSession], Awaitable[None]]) -> None:
    try:
        await db.close()
        async with SessionFactory() as fresh:
            await give_back(fresh)
    except Exception:
        logger.exception("%s could not be handed back on shutdown; stale recovery queues it again", job)
        return
    logger.info("%s handed back to the queue on shutdown", job)


async def run_one_job(kind: JobKind, deps: AnalysisDeps, settings: Settings, *, pause: RateLimitPause) -> bool:
    async with SessionFactory() as db:
        claimed = await _claimed(db, kind)
        if claimed is None:
            return False
        claim = JobClaim(claimed.id, claimed.attempts, claimed.started_at)
        metered = MeteredClient(deps.client)
        try:
            running = kind.run(db, claimed, replace(deps, client=metered))
            await asyncio.wait_for(running, timeout=settings.ai_job_timeout_seconds)
        except asyncio.CancelledError:
            await asyncio.shield(_hand_back(db, kind, claim, tuple(metered.spent), deps.prices))
            raise
        except Exception as error:
            failure = classify_failure(error, claim.job_id, claim.attempts, settings, pause=pause)
            await db.rollback()
            spent = tuple(metered.spent) or spent_replies(error)
            most = settings.ai_quota_refusals
            ended = JobFailure(failure.reason, failure.retry_in, failure.postpone_by, spent, most)
            await kind.fail(db, claim, ended, deps.prices)
            return True
        pause.clear()
        return True


async def _claimed(db: AsyncSession, kind: JobKind) -> Any:
    try:
        return await kind.claim(db)
    except (DBAPIError, PoolTimeout, OSError) as error:
        name = type(error).__name__
        logger.warning("claiming the next %s failed (%s); trying again on the next poll", kind.name, name)
        await db.rollback()
        return None


async def _hand_back(
    db: AsyncSession, kind: JobKind, claim: JobClaim, spent: tuple[ModelReply, ...], prices: PriceBook
) -> None:
    async def requeue(fresh: AsyncSession) -> None:
        await kind.hand_back(fresh, claim, spent=spent, prices=prices)

    await give_back(db, f"{kind.name} {claim.job_id}", requeue)
