from __future__ import annotations

import asyncio
import logging
import signal
from collections.abc import Awaitable, Sequence
from contextlib import suppress
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any

from sqlalchemy.exc import DBAPIError, SQLAlchemyError
from sqlalchemy.exc import TimeoutError as PoolTimeout
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.demo_answers import DemoCodeBook
from app.adapters.demo_model import DemoModelClient
from app.adapters.file_readers import build_file_reader, file_reader_model
from app.adapters.gemini import GeminiClient
from app.adapters.object_store import S3ObjectStore
from app.adapters.ocr_readers import build_page_reader
from app.ai.contracts import ModelClient, ModelReply
from app.ai.errors import spent_replies
from app.ai.metering import MeteredClient
from app.ai.review import review_note
from app.codes.em import em_ladder
from app.codes.icd import IcdCatalog, load_catalog
from app.core.config import Settings, get_settings
from app.core.db import SessionFactory
from app.core.error_reports import start_error_reports
from app.core.errors import Unavailable
from app.core.logging import configure_logging
from app.core.model_prices import PriceBook
from app.models import Analysis
from app.schedule import JOB_CONNECTIONS, scheduled_jobs
from app.services.analysis import (
    AnalysisDeps,
    claim_next,
    fail_attempt,
    postpone_attempt,
    run_analysis,
    still_claimed,
)
from app.services.file_reads import FieldReader
from app.services.job_control import (
    LARGE_READ_BYTES,
    LARGE_READS_AT_ONCE,
    QUOTA_GIVEN_UP,
    quota_given_up,
    requeue_interrupted,
)
from app.services.job_runs import (
    POOL_BUSY_DELAY,
    Failure,
    JobKind,
    RateLimitPause,
    classify_failure,
    give_back,
    run_one_job,
)
from app.services.model_spend import add_unfinished_spend
from app.services.rule_check_runs import claim_check, fail_check, hand_back_check, run_check
from app.services.scanned_reads import reading_scans
from app.services.source_reads import claim_source_read, fail_source_read, hand_back_source_read, run_source_read
from app.services.source_splits import make_next_split

__all__ = [
    "POOL_BUSY_DELAY",
    "READER",
    "STOP_SECONDS",
    "Claim",
    "Failure",
    "RateLimitPause",
    "check_one",
    "classify_failure",
    "connections_needed",
    "largest_read",
    "model_client",
    "process_loops",
    "process_one",
    "run",
    "serve",
    "source_loop",
    "split_once",
    "work_once",
    "worker_loop",
]

logger = logging.getLogger("bodha.worker")
READER = "reader"
PROCESS_NAMES = {"all": "worker", READER: "reader"}
STOP_SECONDS = 60
RULE_CHECKS = JobKind("rule check", claim_check, run_check, fail_check, hand_back_check)
SOURCE_READS = JobKind("file to split", claim_source_read, run_source_read, fail_source_read, hand_back_source_read)
SPLITTING_LOOPS = 2
READS_PER_SPLITTING_LOOP = 4


@dataclass(frozen=True)
class Claim:
    analysis_id: str
    attempts: int
    started_at: datetime | None


async def process_one(
    deps: AnalysisDeps, settings: Settings, *, pause: RateLimitPause | None = None, largest: int | None = None
) -> bool:
    pause = RateLimitPause() if pause is None else pause
    async with SessionFactory() as db:
        claimed = await _claim(db, largest)
        if claimed is None:
            return False
        claim = Claim(claimed.id, claimed.attempts, claimed.started_at)
        metered = MeteredClient(deps.client)
        try:
            reading = run_analysis(db, claimed, replace(deps, client=metered))
            await asyncio.wait_for(reading, timeout=settings.ai_job_timeout_seconds)
        except asyncio.CancelledError:
            await asyncio.shield(_hand_back(db, claim, tuple(metered.spent), deps.prices))
            raise
        except Exception as error:
            failure = classify_failure(error, claim.analysis_id, claim.attempts, settings, pause=pause)
            await db.rollback()
            await _record_spent(db, claim.analysis_id, tuple(metered.spent) or spent_replies(error), deps)
            await _record_failure(db, claim, failure, settings)
            return True
        pause.clear()
        return True


async def _record_failure(db: AsyncSession, claim: Claim, failure: Failure, settings: Settings) -> None:
    if not await still_claimed(db, claim.analysis_id, claim.started_at):
        await db.rollback()
        logger.warning("analysis %s was settled elsewhere; its failure is not recorded", claim.analysis_id)
        return
    analysis = await db.get_one(Analysis, claim.analysis_id)
    if failure.quota and await quota_given_up(
        db, analysis, refusals=settings.ai_quota_refusals, hours=settings.ai_quota_hours
    ):
        await fail_attempt(db, analysis, QUOTA_GIVEN_UP, retry_in=None)
        return
    if failure.postpone_by is not None:
        await postpone_attempt(db, analysis, failure.reason, retry_in=failure.postpone_by)
        return
    await fail_attempt(db, analysis, failure.reason, retry_in=failure.retry_in)


async def _record_spent(db: AsyncSession, analysis_id: str, spent: tuple[ModelReply, ...], deps: AnalysisDeps) -> None:
    if not spent:
        return
    await add_unfinished_spend(db, await db.get_one(Analysis, analysis_id), spent, deps.prices)
    await db.commit()


async def _claim(db: AsyncSession, largest: int | None) -> Analysis | None:
    try:
        return await claim_next(db, largest=largest)
    except (DBAPIError, PoolTimeout, OSError) as error:
        logger.warning("claiming the next analysis failed (%s); trying again on the next poll", type(error).__name__)
        await db.rollback()
        return None


async def _hand_back(db: AsyncSession, claim: Claim, spent: tuple[ModelReply, ...], prices: PriceBook) -> None:
    async def requeue(fresh: AsyncSession) -> None:
        await requeue_interrupted(fresh, claim.analysis_id, claimed_at=claim.started_at, spent=spent, prices=prices)

    await give_back(db, f"analysis {claim.analysis_id}", requeue)


async def worker_loop(
    deps: AnalysisDeps, settings: Settings, pause: RateLimitPause, *, largest: int | None = None
) -> None:
    while True:
        await asyncio.sleep(pause.remaining())
        if not await work_once(deps, settings, pause, largest=largest):
            await asyncio.sleep(settings.ai_poll_seconds)


async def work_once(
    deps: AnalysisDeps, settings: Settings, pause: RateLimitPause, *, largest: int | None = None
) -> bool:
    if await _read_next(deps, settings, pause, largest):
        return True
    return settings.worker_role != READER and await _check_next(deps, settings, pause)


async def _read_next(deps: AnalysisDeps, settings: Settings, pause: RateLimitPause, largest: int | None) -> bool:
    try:
        return await process_one(deps, settings, pause=pause, largest=largest)
    except (SQLAlchemyError, OSError):
        logger.exception("a read could not be finished or recorded; the recovery loop reads it again")
        return False


async def _check_next(deps: AnalysisDeps, settings: Settings, pause: RateLimitPause) -> bool:
    try:
        return await check_one(deps, settings, pause=pause)
    except (SQLAlchemyError, OSError):
        logger.exception("a rule check could not be finished or recorded; the recovery loop checks it again")
        return False


async def check_one(deps: AnalysisDeps, settings: Settings, *, pause: RateLimitPause) -> bool:
    return await run_one_job(RULE_CHECKS, deps, settings, pause=pause)


async def source_loop(deps: AnalysisDeps, settings: Settings, pause: RateLimitPause) -> None:
    while True:
        await asyncio.sleep(pause.remaining())
        if not await split_once(deps, settings, pause):
            await asyncio.sleep(settings.ai_poll_seconds)


async def split_once(deps: AnalysisDeps, settings: Settings, pause: RateLimitPause) -> bool:
    try:
        async with SessionFactory() as db:
            if await make_next_split(db, deps.store):
                return True
        return await run_one_job(SOURCE_READS, deps, settings, pause=pause)
    except (SQLAlchemyError, OSError, Unavailable):
        logger.exception("a file could not be split or read; it is tried again")
        return False


def splitting_loops(settings: Settings) -> int:
    if settings.worker_role == READER:
        return 0
    return min(SPLITTING_LOOPS, max(1, settings.ai_workers // READS_PER_SPLITTING_LOOP))


def reading_loops(settings: Settings) -> int:
    return max(1, settings.ai_workers - splitting_loops(settings))


def connections_needed(settings: Settings) -> int:
    held = reading_loops(settings) + splitting_loops(settings)
    return held + (0 if settings.worker_role == READER else JOB_CONNECTIONS)


def process_loops(deps: AnalysisDeps, settings: Settings) -> list[Awaitable[None]]:
    pause = RateLimitPause()
    reading = range(reading_loops(settings))
    loops = [worker_loop(deps, settings, pause, largest=largest_read(number)) for number in reading]
    if settings.worker_role == READER:
        return loops
    splitting = [source_loop(deps, settings, pause) for _ in range(splitting_loops(settings))]
    return [*loops, *splitting, *scheduled_jobs(deps, settings)]


def largest_read(loop_number: int) -> int | None:
    return None if loop_number < LARGE_READS_AT_ONCE else LARGE_READ_BYTES


def model_client(settings: Settings, icd: IcdCatalog) -> ModelClient:
    if settings.gemini_backend == "demo":
        return DemoModelClient(DemoCodeBook(em_ladder=em_ladder, icd_name=icd.describe))
    return GeminiClient(settings)


async def run() -> None:
    settings = get_settings()
    settings.refuse_small_pool(connections_needed(settings))
    start_error_reports(settings, process=PROCESS_NAMES[settings.worker_role])
    icd = await asyncio.to_thread(load_catalog)
    prices = PriceBook(settings.model_prices)
    pages = build_page_reader(settings)
    fields = FieldReader(build_file_reader(settings), prices, file_reader_model(settings), pages)
    review, store = reading_scans(review_note, pages), S3ObjectStore(settings)
    deps = AnalysisDeps(review, model_client(settings, icd), store, icd, prices, fields=fields, pages=pages)
    stopping = asyncio.Event()
    with suppress(NotImplementedError):
        asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, stopping.set)
    await serve(process_loops(deps, settings), stopping)


async def serve(loops: Sequence[Awaitable[None]], stopping: asyncio.Event) -> None:
    running = [asyncio.ensure_future(loop) for loop in loops]
    stopped = asyncio.ensure_future(stopping.wait())
    ended, _ = await asyncio.wait([stopped, *running], return_when=asyncio.FIRST_COMPLETED)
    await _stop_all([stopped, *running])
    _log_failures(set(running) - ended)
    for task in ended - {stopped}:
        task.result()


async def _stop_all(tasks: list[asyncio.Future[Any]]) -> None:
    logger.info("stopping; the reads and rule checks in flight go back to the queue")
    for task in tasks:
        task.cancel()
    _, late = await asyncio.wait(tasks, timeout=STOP_SECONDS)
    if late:
        logger.error("%d loops or jobs had not stopped %d seconds after the stop", len(late), STOP_SECONDS)


def _log_failures(tasks: set[asyncio.Future[Any]]) -> None:
    for task in tasks:
        if task.done() and not task.cancelled() and task.exception() is not None:
            logger.error("a loop or job failed while stopping", exc_info=task.exception())


if __name__ == "__main__":
    configure_logging()
    asyncio.run(run())
