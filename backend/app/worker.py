from __future__ import annotations

import asyncio
import logging
import signal
import time
from collections.abc import Awaitable, Callable
from contextlib import suppress
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.billing_contract import BillingProvider
from app.adapters.billing_providers import build_billing_providers
from app.adapters.demo_answers import DemoCodeBook
from app.adapters.demo_model import DemoModelClient
from app.adapters.gemini import GeminiClient
from app.adapters.guarded_http import OutboundHttp
from app.adapters.messenger import Messenger, build_messenger
from app.adapters.object_listing import S3ListingStore
from app.adapters.object_store import ObjectStore, S3ObjectStore
from app.adapters.ocr import OcrUnavailable, PageReader
from app.adapters.ocr_readers import build_page_reader
from app.adapters.pdf_text import DocumentUnreadable
from app.adapters.sftp import FileLink, ParamikoLink
from app.ai.contracts import ModelClient
from app.ai.errors import ModelRefused, ModelRequestRejected, ModelUnavailable
from app.ai.review import review_note
from app.codes.em import em_ladder
from app.codes.icd import IcdCatalog, IcdReleaseUnavailable, load_catalog
from app.core.config import Settings, get_settings
from app.core.db import SessionFactory, is_lock_conflict
from app.core.error_reports import start_error_reports
from app.core.logging import configure_logging, log_queue_metrics
from app.core.model_prices import PriceBook
from app.models import Analysis, utcnow
from app.services.ack_polling import poll_acknowledgments
from app.services.analysis import AnalysisDeps, claim_next, fail_attempt, run_analysis, stale_running
from app.services.chart_usage import report_chart_reads
from app.services.daily_rounds import draw_daily_rounds
from app.services.digests import send_due_digests
from app.services.ehr_pull import poll_ehr_connections
from app.services.email_intake import poll_email_intake
from app.services.evaluation_runs import fail_evaluation, fail_stale_evaluations, next_queued_evaluation, run_evaluation
from app.services.file_sweep import sweep_orphan_files
from app.services.intake import poll_intake
from app.services.job_control import queue_counts, requeue_interrupted
from app.services.passage_backfill import backfill_note, unindexed_notes
from app.services.passage_index import PASSAGE_RETENTION_DAYS, prune_passages
from app.services.paypal_charges import charge_due_periods
from app.services.plan_notices import notify_plans_ending
from app.services.provider_messages import send_due_messages
from app.services.release_notes import release_notes, send_release_notes
from app.services.reminders import expire_requests
from app.services.retention import purge_access_logs
from app.services.scanned_pages import notes_awaiting_ocr, read_scanned_pages

logger = logging.getLogger("bodha.worker")
RETRY_DELAYS = (timedelta(seconds=30), timedelta(minutes=2), timedelta(minutes=10))
RECOVERY_INTERVAL_SECONDS = 60
REMINDER_INTERVAL_SECONDS = 300
METRICS_INTERVAL_SECONDS = 60
PURGE_INTERVAL_SECONDS = 86_400
INTAKE_INTERVAL_SECONDS = 60
EHR_INTERVAL_SECONDS = 60
EVALUATION_INTERVAL_SECONDS = 60
SWEEP_INTERVAL_SECONDS = 86_400
PASSAGE_PRUNE_INTERVAL_SECONDS = 86_400
PASSAGE_CATCH_UP_INTERVAL_SECONDS = 300
PASSAGE_CATCH_UP_BATCH = 200
PASSAGE_CATCH_UP_SECONDS = 120
CHART_REPORT_INTERVAL_SECONDS = 300
PAYPAL_CHARGE_INTERVAL_SECONDS = 3_600
PLAN_NOTICE_INTERVAL_SECONDS = 3_600
RELEASE_NOTES_INTERVAL_SECONDS = 3_600
ACKNOWLEDGMENT_INTERVAL_SECONDS = 600
DAILY_ROUND_INTERVAL_SECONDS = 300
OCR_INTERVAL_SECONDS = 30
OCR_BATCH = 20
OCR_SECONDS = 120
STALE_EVALUATION = timedelta(hours=6)
PERMANENT_FAILURES = (DocumentUnreadable, ModelRefused, ModelRequestRejected, IcdReleaseUnavailable)
LOCK_CONFLICT_REASON = "Another change to this visit was being saved at the same moment."


def failure_reason(error: Exception) -> str:
    if isinstance(error, DBAPIError) and is_lock_conflict(error):
        return LOCK_CONFLICT_REASON
    if isinstance(error, TimeoutError):
        return "Reading this note took too long."
    if isinstance(error, PERMANENT_FAILURES + (ModelUnavailable,)) and str(error):
        return str(error)
    if isinstance(error, OSError):
        return "A storage or network error stopped the read."
    return f"Something went wrong while reading this note ({type(error).__name__})."


def retry_delay(attempts: int, settings: Settings) -> timedelta | None:
    if attempts >= settings.ai_max_attempts:
        return None
    return RETRY_DELAYS[min(attempts, len(RETRY_DELAYS)) - 1]


async def process_one(deps: AnalysisDeps, settings: Settings) -> bool:
    async with SessionFactory() as db:
        claimed = await _claim(db)
        if claimed is None:
            return False
        analysis_id, attempts = claimed.id, claimed.attempts
        try:
            await asyncio.wait_for(run_analysis(db, claimed, deps), timeout=settings.ai_job_timeout_seconds)
            return True
        except asyncio.CancelledError:
            await asyncio.shield(_hand_back(analysis_id))
            raise
        except PERMANENT_FAILURES as error:
            reason, retry_in = failure_reason(error), None
        except (ModelUnavailable, TimeoutError, OSError) as error:
            reason, retry_in = failure_reason(error), retry_delay(attempts, settings)
        except DBAPIError as error:
            reason, retry_in = failure_reason(error), _database_retry(analysis_id, error, attempts, settings)
        except Exception as error:
            logger.exception("analysis %s failed unexpectedly", analysis_id)
            reason, retry_in = failure_reason(error), None
        await db.rollback()
        await fail_attempt(db, await db.get_one(Analysis, analysis_id), reason, retry_in=retry_in)
        return True


def _database_retry(analysis_id: str, error: DBAPIError, attempts: int, settings: Settings) -> timedelta | None:
    if is_lock_conflict(error):
        logger.warning("analysis %s met a lock held by another change; it is read again", analysis_id)
        return retry_delay(attempts, settings)
    logger.exception("analysis %s failed unexpectedly", analysis_id)
    return None


async def _claim(db: AsyncSession) -> Analysis | None:
    try:
        return await claim_next(db)
    except (DBAPIError, OSError) as error:
        logger.warning("claiming the next analysis failed (%s); trying again on the next poll", type(error).__name__)
        await db.rollback()
        return None


async def _hand_back(analysis_id: str) -> None:
    async with SessionFactory() as db:
        await requeue_interrupted(db, analysis_id)
    logger.info("analysis %s handed back to the queue on shutdown", analysis_id)


async def worker_loop(deps: AnalysisDeps, settings: Settings) -> None:
    while True:
        if not await process_one(deps, settings):
            await asyncio.sleep(settings.ai_poll_seconds)


async def recover_stale_once(settings: Settings) -> None:
    older_than = timedelta(seconds=settings.ai_job_timeout_seconds * 2)
    async with SessionFactory() as db:
        for analysis in await stale_running(db, older_than=older_than):
            await fail_attempt(
                db, analysis, "worker stopped while running", retry_in=retry_delay(analysis.attempts, settings)
            )


async def reminder_loop(messenger: Messenger) -> None:
    while True:
        try:
            async with SessionFactory() as db:
                await expire_requests(db, messenger)
                await send_due_messages(db, messenger, utcnow())
                await send_due_digests(db, messenger, utcnow())
        except Exception:
            logger.exception("provider reminders failed")
        await asyncio.sleep(REMINDER_INTERVAL_SECONDS)


async def metrics_loop() -> None:
    while True:
        try:
            async with SessionFactory() as db:
                queued, running = await queue_counts(db)
            log_queue_metrics(logger, queued=queued, running=running, at=datetime.now(UTC))
        except Exception:
            logger.exception("queue metrics failed")
        await asyncio.sleep(METRICS_INTERVAL_SECONDS)


async def every(seconds: float, name: str, job: Callable[[], Awaitable[object]]) -> None:
    while True:
        try:
            await job()
        except Exception:
            logger.exception("%s failed", name)
        await asyncio.sleep(seconds)


async def poll_intake_once(store: S3ListingStore) -> None:
    async with SessionFactory() as db:
        await poll_intake(db, store, utcnow())


async def poll_email_intake_once(store: S3ListingStore, inbound: S3ListingStore) -> None:
    async with SessionFactory() as db:
        await poll_email_intake(db, store, utcnow(), inbound=inbound)


async def poll_ehr_once(store: S3ListingStore, outbound: OutboundHttp) -> None:
    async with SessionFactory() as db:
        await poll_ehr_connections(db, store, outbound, utcnow())


async def sweep_files_once(store: S3ListingStore) -> None:
    async with SessionFactory() as db:
        await sweep_orphan_files(db, store, utcnow())


async def prune_passages_once() -> None:
    async with SessionFactory() as db:
        await prune_passages(db, utcnow().date())


async def index_missing_passages_once(
    *, batch: int = PASSAGE_CATCH_UP_BATCH, seconds: float = PASSAGE_CATCH_UP_SECONDS
) -> int:
    stop_at = time.monotonic() + seconds
    total = 0
    while True:
        indexed = await _index_passage_batch(batch)
        total += indexed
        if indexed < batch or time.monotonic() >= stop_at:
            return total


async def _index_passage_batch(batch: int) -> int:
    since = utcnow().date() - timedelta(days=PASSAGE_RETENTION_DAYS)
    async with SessionFactory() as db:
        missing = await unindexed_notes(db, since=since, limit=batch)
    indexed = 0
    for note_id in missing:
        try:
            async with SessionFactory() as db:
                await backfill_note(db, note_id)
            indexed += 1
        except Exception:
            logger.exception("indexing the passages of note %s failed", note_id)
    return indexed


async def read_scanned_pages_once(
    store: ObjectStore, reader: PageReader, *, batch: int = OCR_BATCH, seconds: float = OCR_SECONDS
) -> int:
    async with SessionFactory() as db:
        waiting = await notes_awaiting_ocr(db, limit=batch)
    stop_at = time.monotonic() + seconds
    handled = 0
    for note_id in waiting:
        if time.monotonic() >= stop_at:
            break
        try:
            handled += await _read_note_pages(store, reader, note_id)
        except OcrUnavailable as error:
            logger.warning("scanned pages wait for page reading: %s", error.message)
            break
    return handled


async def _read_note_pages(store: ObjectStore, reader: PageReader, note_id: str) -> int:
    try:
        async with SessionFactory() as db:
            return int(await read_scanned_pages(db, store, reader, note_id) is not None)
    except OcrUnavailable:
        raise
    except Exception as error:
        logger.warning("reading the scanned pages of note %s failed (%s)", note_id, type(error).__name__)
        return 0


def scanned_page_job(store: ObjectStore, settings: Settings) -> Awaitable[None]:
    reader = build_page_reader(settings)
    return every(OCR_INTERVAL_SECONDS, "scanned page reading", lambda: read_scanned_pages_once(store, reader))


async def poll_acknowledgments_once(store: ObjectStore, link: FileLink) -> None:
    async with SessionFactory() as db:
        await poll_acknowledgments(db, store, link, utcnow())


async def send_release_notes_once(messenger: Messenger) -> None:
    notes = await asyncio.to_thread(release_notes)
    async with SessionFactory() as db:
        await send_release_notes(db, messenger, notes)


async def draw_daily_rounds_once() -> None:
    async with SessionFactory() as db:
        await draw_daily_rounds(db, utcnow())


async def notify_plans_ending_once() -> None:
    async with SessionFactory() as db:
        await notify_plans_ending(db, utcnow())


async def report_chart_reads_once(billing: dict[str, BillingProvider]) -> None:
    async with SessionFactory() as db:
        await report_chart_reads(db, billing)


async def charge_paypal_once(billing: dict[str, BillingProvider]) -> None:
    async with SessionFactory() as db:
        await charge_due_periods(db, billing, utcnow())


def billing_jobs(billing: dict[str, BillingProvider]) -> list[Awaitable[None]]:
    return [
        every(CHART_REPORT_INTERVAL_SECONDS, "chart reads to Stripe", lambda: report_chart_reads_once(billing)),
        every(PAYPAL_CHARGE_INTERVAL_SECONDS, "PayPal monthly charges", lambda: charge_paypal_once(billing)),
    ]


async def evaluate_once(deps: AnalysisDeps) -> None:
    async with SessionFactory() as db:
        await fail_stale_evaluations(db, older_than=STALE_EVALUATION)
        run_id = await next_queued_evaluation(db)
        if run_id is None:
            return
        try:
            await run_evaluation(db, run_id, deps)
        except Exception as error:
            await db.rollback()
            await fail_evaluation(db, run_id, failure_reason(error))
            raise


def model_client(settings: Settings, icd: IcdCatalog) -> ModelClient:
    if settings.gemini_backend == "demo":
        return DemoModelClient(DemoCodeBook(em_ladder=em_ladder, icd_name=icd.describe))
    return GeminiClient(settings)


async def purge_loop() -> None:
    while True:
        try:
            async with SessionFactory() as db:
                await purge_access_logs(db, utcnow())
        except Exception:
            logger.exception("access log purge failed")
        await asyncio.sleep(PURGE_INTERVAL_SECONDS)


async def run() -> None:
    settings = get_settings()
    start_error_reports(settings, process="worker")
    icd = await asyncio.to_thread(load_catalog)
    deps = AnalysisDeps(
        review_note, model_client(settings, icd), S3ObjectStore(settings), icd, PriceBook(settings.model_prices)
    )
    loops = [worker_loop(deps, settings) for _ in range(settings.ai_workers)]
    messenger, listing = build_messenger(settings), S3ListingStore(settings)
    inbound = S3ListingStore(settings, bucket=settings.email_intake_bucket) if settings.email_intake_bucket else listing
    billing = build_billing_providers(settings)
    link = ParamikoLink(timeout_seconds=settings.clearinghouse_timeout_seconds)
    everything = asyncio.gather(
        *loops,
        every(RECOVERY_INTERVAL_SECONDS, "stale read recovery", lambda: recover_stale_once(settings)),
        reminder_loop(messenger),
        metrics_loop(),
        purge_loop(),
        every(INTAKE_INTERVAL_SECONDS, "intake", lambda: poll_intake_once(listing)),
        every(INTAKE_INTERVAL_SECONDS, "email intake", lambda: poll_email_intake_once(listing, inbound)),
        every(EHR_INTERVAL_SECONDS, "EHR pull", lambda: poll_ehr_once(listing, OutboundHttp())),
        every(EVALUATION_INTERVAL_SECONDS, "evaluation", lambda: evaluate_once(deps)),
        every(SWEEP_INTERVAL_SECONDS, "orphan file sweep", lambda: sweep_files_once(listing)),
        every(PASSAGE_PRUNE_INTERVAL_SECONDS, "passage prune", prune_passages_once),
        every(PASSAGE_CATCH_UP_INTERVAL_SECONDS, "passage catch-up", index_missing_passages_once),
        scanned_page_job(deps.store, settings),
        *billing_jobs(billing),
        every(PLAN_NOTICE_INTERVAL_SECONDS, "plan ending notices", notify_plans_ending_once),
        every(DAILY_ROUND_INTERVAL_SECONDS, "daily review rounds", draw_daily_rounds_once),
        every(RELEASE_NOTES_INTERVAL_SECONDS, "release notes", lambda: send_release_notes_once(messenger)),
        every(
            ACKNOWLEDGMENT_INTERVAL_SECONDS,
            "clearinghouse responses",
            lambda: poll_acknowledgments_once(deps.store, link),
        ),
    )
    with suppress(NotImplementedError):
        asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, everything.cancel)
    with suppress(asyncio.CancelledError):
        await everything


if __name__ == "__main__":
    configure_logging()
    asyncio.run(run())
