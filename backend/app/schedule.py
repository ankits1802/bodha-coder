from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.billing_contract import BillingProvider
from app.adapters.billing_providers import build_billing_providers
from app.adapters.guarded_http import OutboundHttp
from app.adapters.messenger import Messenger, build_messenger
from app.adapters.object_listing import S3ListingStore
from app.adapters.object_store import ObjectStore
from app.adapters.ocr import OcrUnavailable, PageReader
from app.adapters.ocr_readers import build_page_reader
from app.adapters.sftp import FileLink, ParamikoLink
from app.core.config import Settings
from app.core.db import SessionFactory, exclusive_job
from app.core.each import each_apart
from app.core.logging import log_queue_metrics
from app.models import utcnow
from app.services import rule_check_runs
from app.services.ack_polling import poll_acknowledgments
from app.services.analysis import AnalysisDeps, recover_stale_reads
from app.services.assignment_release import release_notes_of_people_gone
from app.services.audit_heads import check_audit_chains
from app.services.chart_usage import report_chart_reads
from app.services.daily_rounds import draw_daily_rounds
from app.services.digests import send_due_digests
from app.services.ehr_pull import poll_ehr_connections
from app.services.email_intake import poll_email_intake
from app.services.evaluation_runs import fail_evaluation, fail_stale_evaluations, next_queued_evaluation, run_evaluation
from app.services.file_reads import FieldReader
from app.services.file_sweep import sweep_orphan_files
from app.services.intake import poll_intake
from app.services.job_control import failure_reason, queue_counts
from app.services.passage_backfill import backfill_note, unindexed_notes
from app.services.passage_index import PASSAGE_RETENTION_DAYS, prune_passages
from app.services.paypal_charges import charge_due_periods
from app.services.plan_notices import notify_plans_ending
from app.services.provider_messages import send_due_messages
from app.services.release_notes import release_notes, send_release_notes
from app.services.reminders import expire_requests
from app.services.retention import purge_access_logs
from app.services.rule_jobs import claim_rule_job, finish_rule_job
from app.services.scanned_pages import OcrAttempts, give_up_on_pages, notes_awaiting_ocr, read_scanned_pages
from app.services.source_reads import recover_stale_source_reads

__all__ = [
    "JOB_CONNECTIONS",
    "JOB_SLOTS",
    "OWN_SLOT_JOBS",
    "REMINDER_LOCK",
    "every",
    "index_missing_passages_once",
    "read_scanned_pages_once",
    "recover_stale_once",
    "reevaluate_rules_once",
    "scheduled_jobs",
    "send_reminders_once",
]

logger = logging.getLogger("bodha.worker")
JOB_SLOTS = 2
OWN_SLOT_JOBS = 3
JOB_CONNECTIONS = JOB_SLOTS * 2 + OWN_SLOT_JOBS
REMINDER_LOCK = "provider reminders"
RULE_RECHECK_LOCK = "project rule re-checks"
RECOVERY_INTERVAL_SECONDS = 60
REMINDER_INTERVAL_SECONDS = 300
METRICS_INTERVAL_SECONDS = 60
PURGE_INTERVAL_SECONDS = 86_400
INTAKE_INTERVAL_SECONDS = 60
EHR_INTERVAL_SECONDS = 60
EVALUATION_INTERVAL_SECONDS = 60
SWEEP_INTERVAL_SECONDS = 86_400
AUDIT_CHECK_INTERVAL_SECONDS = 3_600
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
RELEASE_INTERVAL_SECONDS = 300
OCR_INTERVAL_SECONDS = 30
RULE_RECHECK_INTERVAL_SECONDS = 15
RULE_RECHECK_SECONDS = 120
OCR_BATCH = 20
OCR_SECONDS = 120
STALE_EVALUATION = timedelta(hours=6)
Job = Callable[[], Awaitable[object]]


async def every(slots: asyncio.Semaphore, seconds: float, name: str, job: Job) -> None:
    while True:
        try:
            async with slots:
                await job()
        except Exception:
            logger.exception("%s failed", name)
        await asyncio.sleep(seconds)


def scheduled_jobs(deps: AnalysisDeps, settings: Settings) -> list[Awaitable[None]]:
    shared = asyncio.Semaphore(JOB_SLOTS)
    own = [every(asyncio.Semaphore(1), *job) for job in _own_slot_jobs(deps, settings)]
    return [*own, *(every(shared, seconds, name, job) for seconds, name, job in _shared_jobs(deps, settings))]


def _own_slot_jobs(deps: AnalysisDeps, settings: Settings) -> list[tuple[float, str, Job]]:
    return [
        (EVALUATION_INTERVAL_SECONDS, "evaluation", evaluation_job(deps)),
        (METRICS_INTERVAL_SECONDS, "queue metrics", report_queue_once),
        (RECOVERY_INTERVAL_SECONDS, "stale read recovery", lambda: recover_stale_once(settings)),
    ]


def _shared_jobs(deps: AnalysisDeps, settings: Settings) -> list[tuple[float, str, Job]]:
    messenger, listing = build_messenger(settings), S3ListingStore(settings)
    inbound = S3ListingStore(settings, bucket=settings.email_intake_bucket) if settings.email_intake_bucket else listing
    billing = build_billing_providers(settings)
    link = ParamikoLink(timeout_seconds=settings.clearinghouse_timeout_seconds)
    reader = build_page_reader(settings)
    ocr_attempts = OcrAttempts()
    return [
        (REMINDER_INTERVAL_SECONDS, "provider reminders", lambda: send_reminders_once(messenger)),
        (PURGE_INTERVAL_SECONDS, "access log purge", purge_access_logs_once),
        (INTAKE_INTERVAL_SECONDS, "intake", lambda: poll_intake_once(listing, deps.fields)),
        (
            INTAKE_INTERVAL_SECONDS,
            "email intake",
            lambda: poll_email_intake_once(listing, inbound, reader, deps.fields),
        ),
        (EHR_INTERVAL_SECONDS, "EHR pull", lambda: poll_ehr_once(listing, OutboundHttp(), deps.fields)),
        (SWEEP_INTERVAL_SECONDS, "orphan file sweep", lambda: sweep_files_once(listing)),
        (AUDIT_CHECK_INTERVAL_SECONDS, "audit chain check", lambda: check_audit_chains_once(listing)),
        (PASSAGE_PRUNE_INTERVAL_SECONDS, "passage prune", prune_passages_once),
        (PASSAGE_CATCH_UP_INTERVAL_SECONDS, "passage catch-up", index_missing_passages_once),
        (RULE_RECHECK_INTERVAL_SECONDS, "project rule re-checks", reevaluate_rules_once),
        (
            OCR_INTERVAL_SECONDS,
            "scanned page reading",
            lambda: read_scanned_pages_once(deps.store, reader, attempts=ocr_attempts),
        ),
        (CHART_REPORT_INTERVAL_SECONDS, "chart reads to Stripe", lambda: report_chart_reads_once(billing)),
        (PAYPAL_CHARGE_INTERVAL_SECONDS, "PayPal monthly charges", lambda: charge_paypal_once(billing)),
        (RELEASE_INTERVAL_SECONDS, "notes of people gone", release_notes_once),
        (PLAN_NOTICE_INTERVAL_SECONDS, "plan ending notices", notify_plans_ending_once),
        (DAILY_ROUND_INTERVAL_SECONDS, "daily review rounds", draw_daily_rounds_once),
        (RELEASE_NOTES_INTERVAL_SECONDS, "release notes", lambda: send_release_notes_once(messenger)),
        (
            ACKNOWLEDGMENT_INTERVAL_SECONDS,
            "clearinghouse responses",
            lambda: poll_acknowledgments_once(deps.store, link),
        ),
    ]


async def recover_stale_once(settings: Settings) -> int:
    older_than = timedelta(seconds=settings.ai_job_timeout_seconds * 2)
    async with SessionFactory() as db:
        reads = await recover_stale_reads(db, older_than=older_than, max_attempts=settings.ai_max_attempts)
        checks = await rule_check_runs.recover_stale_checks(
            db, older_than=older_than, max_attempts=settings.ai_max_attempts
        )
        sources = await recover_stale_source_reads(db, older_than=older_than, max_attempts=settings.ai_max_attempts)
        return reads + checks + sources


async def send_reminders_once(messenger: Messenger) -> bool:
    async with SessionFactory() as db, exclusive_job(db, REMINDER_LOCK) as held:
        if not held:
            return False
        steps: tuple[Callable[[], Awaitable[int]], ...] = (
            lambda: expire_requests(db, messenger),
            lambda: send_due_messages(db, messenger, utcnow()),
            lambda: send_due_digests(db, messenger, utcnow()),
        )
        await each_apart(db, steps, lambda step: step(), job="provider reminders")
        return True


async def report_queue_once() -> None:
    async with SessionFactory() as db:
        queued, running = await queue_counts(db)
    log_queue_metrics(logger, queued=queued, running=running, at=datetime.now(UTC))


async def purge_access_logs_once() -> None:
    async with SessionFactory() as db:
        await purge_access_logs(db, utcnow())


async def poll_intake_once(store: S3ListingStore, fields: FieldReader | None) -> None:
    async with SessionFactory() as db:
        await poll_intake(db, store, utcnow(), fields=fields)


async def poll_email_intake_once(
    store: S3ListingStore, inbound: S3ListingStore, reader: PageReader, fields: FieldReader | None
) -> None:
    async with SessionFactory() as db:
        await poll_email_intake(db, store, utcnow(), inbound=inbound, reader=reader, fields=fields)


async def poll_ehr_once(store: S3ListingStore, outbound: OutboundHttp, fields: FieldReader | None) -> None:
    async with SessionFactory() as db:
        await poll_ehr_connections(db, store, outbound, utcnow(), fields=fields)


async def sweep_files_once(store: S3ListingStore) -> None:
    async with SessionFactory() as db:
        await sweep_orphan_files(db, store, utcnow())


async def check_audit_chains_once(store: S3ListingStore) -> None:
    async with SessionFactory() as db:
        await check_audit_chains(db, store, utcnow())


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


async def reevaluate_rules_once(*, seconds: float = RULE_RECHECK_SECONDS) -> int:
    async with SessionFactory() as db, exclusive_job(db, RULE_RECHECK_LOCK) as held:
        if not held:
            return 0
        return await _reevaluate_projects(db, time.monotonic() + seconds)


async def _reevaluate_projects(db: AsyncSession, stop_at: float) -> int:
    failed: set[str] = set()
    done = 0
    while time.monotonic() < stop_at:
        claim = await claim_rule_job(db, skip=failed)
        if claim is None:
            break
        try:
            await finish_rule_job(db, claim)
            done += 1
        except Exception:
            await db.rollback()
            logger.exception("re-checking the rules of project %s failed", claim.project_id)
            failed.add(claim.project_id)
    return done


async def read_scanned_pages_once(
    store: ObjectStore,
    reader: PageReader,
    *,
    attempts: OcrAttempts | None = None,
    batch: int = OCR_BATCH,
    seconds: float = OCR_SECONDS,
) -> int:
    attempts = attempts or OcrAttempts()
    async with SessionFactory() as db:
        waiting = await notes_awaiting_ocr(db, limit=batch, resting=attempts.resting(utcnow()))
    stop_at = time.monotonic() + seconds
    handled = 0
    for note_id in waiting:
        if time.monotonic() >= stop_at:
            break
        try:
            handled += await _read_note_pages(store, reader, note_id, attempts)
        except OcrUnavailable as error:
            logger.warning("scanned pages wait for page reading: %s", error.message)
            attempts.paused(note_id, utcnow())
            break
    return handled


async def _read_note_pages(store: ObjectStore, reader: PageReader, note_id: str, attempts: OcrAttempts) -> int:
    try:
        async with SessionFactory() as db:
            done = await read_scanned_pages(db, store, reader, note_id) is not None
    except OcrUnavailable:
        raise
    except Exception as error:
        logger.warning("reading the scanned pages of note %s failed (%s)", note_id, type(error).__name__)
        if attempts.failed(note_id, utcnow()):
            async with SessionFactory() as db:
                await give_up_on_pages(db, note_id)
            attempts.forget(note_id)
        return 0
    attempts.forget(note_id)
    return int(done)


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


async def release_notes_once() -> None:
    async with SessionFactory() as db:
        await release_notes_of_people_gone(db)


async def notify_plans_ending_once() -> None:
    async with SessionFactory() as db:
        await notify_plans_ending(db, utcnow())


async def report_chart_reads_once(billing: dict[str, BillingProvider]) -> None:
    async with SessionFactory() as db:
        await report_chart_reads(db, billing)


async def charge_paypal_once(billing: dict[str, BillingProvider]) -> None:
    async with SessionFactory() as db:
        await charge_due_periods(db, billing, utcnow())


def evaluation_job(deps: AnalysisDeps) -> Job:
    started = False

    async def job() -> None:
        nonlocal started
        orphaned_after = STALE_EVALUATION if started else timedelta(0)
        started = True
        await evaluate_once(deps, older_than=orphaned_after)

    return job


async def evaluate_once(deps: AnalysisDeps, *, older_than: timedelta = STALE_EVALUATION) -> None:
    async with SessionFactory() as db:
        await fail_stale_evaluations(db, older_than=older_than)
        run_id = await next_queued_evaluation(db)
        if run_id is None:
            return
        try:
            await run_evaluation(db, run_id, deps)
        except Exception as error:
            await db.rollback()
            await fail_evaluation(db, run_id, failure_reason(error))
            raise
