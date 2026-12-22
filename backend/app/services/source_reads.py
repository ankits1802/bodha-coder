from __future__ import annotations

import asyncio
from collections.abc import Sequence
from datetime import timedelta
from itertools import chain

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters import documents
from app.adapters.object_store import source_file_key
from app.adapters.pdf_copies import SplitRefused
from app.ai.contracts import ModelReply
from app.ai.note_boundaries import BOUNDARIES_VERSION, PageAnswer, WindowReading, ask_boundaries, windows
from app.ai.page_transcripts import with_words
from app.core.calendar import today_in, zone_named
from app.core.each import all_or_none
from app.core.model_prices import PriceBook
from app.models import Practice, SourceFile, SourceRead, utcnow
from app.services.analysis import AnalysisDeps
from app.services.claimed_jobs import (
    FAILED,
    JobClaim,
    JobFailure,
    add_job_spend,
    claim_job,
    fail_job,
    hand_back_job,
    job_still_claimed,
    recover_stale_jobs,
)
from app.services.scanned_reads import read_pages
from app.services.source_boundaries import ProposedSplit, proposed_split
from app.services.source_splits import split_as_one

__all__ = [
    "claim_source_read",
    "fail_source_read",
    "hand_back_source_read",
    "latest_readings",
    "recover_stale_source_reads",
    "run_source_read",
]

ANSWERED = "answered"
WINDOWS_AT_ONCE = 3
OCR_SECONDS = 600.0
STOPPED_WHILE_READING = "worker stopped while reading a file to split"
FILE_GONE = "the file was removed before it was read"


async def claim_source_read(db: AsyncSession) -> SourceRead | None:
    return await claim_job(db, SourceRead)


async def run_source_read(db: AsyncSession, read: SourceRead, deps: AnalysisDeps) -> None:
    claimed_at = read.started_at
    source = await db.get_one(SourceFile, read.source_id, populate_existing=True)
    state, key = source.state, source_file_key(source.practice_id, source.id)
    practice = await db.get_one(Practice, source.practice_id)
    today = today_in(zone_named(practice.time_zone))
    await db.commit()
    if state != "reading":
        read.status, read.finished_at, read.error = FAILED, utcnow(), FILE_GONE
        await db.commit()
        return
    found = await _read_windows(deps, await deps.store.get(key))
    if not await job_still_claimed(db, SourceRead, read.id, claimed_at):
        await db.rollback()
        return
    readings = [window.pages for window in found]
    _keep_answer(read, found, deps.prices)
    source = await db.get_one(SourceFile, read.source_id, with_for_update=True, populate_existing=True)
    if source.state == "reading":
        if _is_one_note(proposed_split(readings, today=today)):
            await split_as_one(db, source)
        else:
            source.state = "waiting"
    await db.commit()


def _is_one_note(split: ProposedSplit) -> bool:
    return len(split.notes) == 1 and not split.left_out and not split.needs_check


async def _read_windows(deps: AnalysisDeps, pdf: bytes) -> list[WindowReading]:
    texts = await _page_texts(deps, pdf)
    slots = asyncio.Semaphore(WINDOWS_AT_ONCE)

    async def read(pages: range) -> WindowReading:
        async with slots:
            shown = await _shown_pages(pdf, pages)
            return await ask_boundaries(deps.client, {page: texts[page - 1] for page in pages}, shown)

    return await all_or_none([read(pages) for pages in windows(len(texts))])


async def _page_texts(deps: AnalysisDeps, pdf: bytes) -> list[str]:
    layer = await documents.pdf_layer(pdf)
    words = await read_pages(pdf, layer.scanned, deps.pages, seconds=OCR_SECONDS) if deps.pages else {}
    return [with_words(text, words.get(number, "")) for number, text in enumerate(layer.pages, start=1)]


async def _shown_pages(pdf: bytes, pages: range) -> bytes | None:
    try:
        return await documents.split_pdf(pdf, pages)
    except SplitRefused:
        return None


def _keep_answer(read: SourceRead, found: Sequence[WindowReading], prices: PriceBook) -> None:
    replies: tuple[ModelReply, ...] = tuple(chain.from_iterable(window.replies for window in found))
    read.answer = {"windows": [[page.model_dump() for page in window.pages] for window in found]}
    read.prompt_version, read.error = BOUNDARIES_VERSION, None
    read.status, read.finished_at = ANSWERED, utcnow()
    add_job_spend(read, replies, prices)


async def latest_readings(db: AsyncSession, source_id: str) -> list[list[PageAnswer]]:
    answer = await db.scalar(
        select(SourceRead.answer)
        .where(SourceRead.source_id == source_id, SourceRead.status == ANSWERED)
        .order_by(SourceRead.created_at.desc(), SourceRead.id.desc())
        .limit(1)
    )
    found = answer["windows"] if answer else []
    return [[PageAnswer.model_validate(page) for page in window] for window in found]


async def fail_source_read(db: AsyncSession, claim: JobClaim, failure: JobFailure, prices: PriceBook) -> None:
    read = await fail_job(db, SourceRead, claim, failure, prices)
    if read is None:
        return
    await _name_failure(db, read)
    await db.commit()


async def _name_failure(db: AsyncSession, read: SourceRead) -> None:
    source = await db.get_one(SourceFile, read.source_id, with_for_update=True, populate_existing=True)
    if read.status == FAILED and source.state == "reading":
        source.state, source.error = "failed", read.error


async def hand_back_source_read(
    db: AsyncSession, claim: JobClaim, *, spent: Sequence[ModelReply], prices: PriceBook
) -> None:
    await hand_back_job(db, SourceRead, claim, spent=spent, prices=prices)


async def recover_stale_source_reads(db: AsyncSession, *, older_than: timedelta, max_attempts: int) -> int:
    found = await recover_stale_jobs(
        db, SourceRead, STOPPED_WHILE_READING, older_than=older_than, max_attempts=max_attempts
    )
    for read in found:
        await _name_failure(db, read)
    await db.commit()
    return len(found)
