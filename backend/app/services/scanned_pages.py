from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.object_store import ObjectStore, note_words_key
from app.adapters.ocr import OcrRefused, PageLines, PageReader
from app.adapters.pdf_pages import page_pdf, pdf_pages
from app.adapters.pdf_text import DocumentUnreadable
from app.core.db import exclusive_job
from app.models import CLOSED_STATUSES, Note, OcrRun, Practice, new_id
from app.models.notes import AUDITED
from app.models.ocr_runs import OCR_NOT_NEEDED, OCR_READ, OCR_REFUSED
from app.services.page_words import WORDS_TYPE, current_run, words_file

__all__ = [
    "OCR_ATTEMPTS",
    "OCR_NOTE_STATUSES",
    "OCR_PAGE_CAP",
    "OCR_RETRY_AFTER",
    "OcrAttempts",
    "give_up_on_pages",
    "notes_awaiting_ocr",
    "read_scanned_pages",
]

OCR_PAGE_CAP = 20
OCR_ATTEMPTS = 3
OCR_RETRY_AFTER = timedelta(minutes=10)
OCR_NOTE_STATUSES = ("ready", "approved", "exported", AUDITED)
OCR_LOCK = "scanned page reading"


@dataclass(frozen=True)
class NoteDocument:
    practice_id: str
    note_id: str
    file_key: str
    file_sha256: str


@dataclass(frozen=True)
class PagesRead:
    lines: dict[int, PageLines]
    skipped: tuple[int, ...]


@dataclass
class OcrAttempts:
    retry_after: timedelta = OCR_RETRY_AFTER
    failures: dict[str, int] = field(default_factory=dict)
    resting_until: dict[str, datetime] = field(default_factory=dict)

    def resting(self, now: datetime) -> frozenset[str]:
        return frozenset(note_id for note_id, until in self.resting_until.items() if now < until)

    def failed(self, note_id: str, now: datetime) -> bool:
        count = self.failures.get(note_id, 0) + 1
        self.failures[note_id] = count
        self.resting_until[note_id] = now + self.retry_after * 2 ** (count - 1)
        return count >= OCR_ATTEMPTS

    def paused(self, note_id: str, now: datetime) -> None:
        self.resting_until[note_id] = now + self.retry_after

    def forget(self, note_id: str) -> None:
        self.failures.pop(note_id, None)
        self.resting_until.pop(note_id, None)


async def notes_awaiting_ocr(db: AsyncSession, *, limit: int, resting: frozenset[str] = frozenset()) -> list[str]:
    read = select(OcrRun.id).where(OcrRun.note_id == Note.id, OcrRun.file_sha256 == Note.file_sha256).exists()
    query = (
        select(Note.id)
        .join(Practice, Practice.id == Note.practice_id)
        .where(Note.status.in_(OCR_NOTE_STATUSES), Practice.status.not_in(CLOSED_STATUSES), ~read)
        .where(Note.id.not_in(resting))
        .order_by(Note.created_at.desc(), Note.id)
        .limit(limit)
    )
    return list((await db.scalars(query)).all())


async def give_up_on_pages(db: AsyncSession, note_id: str) -> None:
    async with exclusive_job(db, f"{OCR_LOCK}:{note_id}") as held:
        if not held:
            return
        note = await db.get_one(Note, note_id)
        if await current_run(db, note) is not None:
            return
        run = OcrRun(id=new_id(), note_id=note.id, file_sha256=note.file_sha256, pages_read=0)
        db.add(_ended(run, OCR_REFUSED))
        await db.commit()


async def read_scanned_pages(db: AsyncSession, store: ObjectStore, reader: PageReader, note_id: str) -> OcrRun | None:
    async with exclusive_job(db, f"{OCR_LOCK}:{note_id}") as held:
        if not held:
            return None
        note = await db.get_one(Note, note_id)
        found = await current_run(db, note)
        if found is not None:
            return found
        document = NoteDocument(note.practice_id, note.id, note.file_key, note.file_sha256)
        await db.commit()
        run = await _new_run(store, reader, document)
        db.add(run)
        await db.commit()
        return run


async def _new_run(store: ObjectStore, reader: PageReader, document: NoteDocument) -> OcrRun:
    run = OcrRun(id=new_id(), note_id=document.note_id, file_sha256=document.file_sha256, pages_read=0)
    if not await store.exists(document.file_key):
        return _ended(run, OCR_REFUSED)
    pdf = await store.get(document.file_key)
    try:
        lacking = (await asyncio.to_thread(pdf_pages, pdf)).without_text
    except DocumentUnreadable:
        return _ended(run, OCR_REFUSED)
    if not lacking:
        return _ended(run, OCR_NOT_NEEDED)
    read = await _read_pages(pdf, lacking, reader)
    run.engine, run.pages_read, run.pages_skipped = reader.name, len(read.lines), len(read.skipped)
    if not read.lines:
        run.outcome = OCR_REFUSED
        return run
    run.words_key = note_words_key(document.practice_id, document.note_id, run.id)
    await store.put(run.words_key, words_file(read.lines, read.skipped), content_type=WORDS_TYPE)
    run.outcome = OCR_READ
    return run


def _ended(run: OcrRun, outcome: str) -> OcrRun:
    run.outcome, run.pages_skipped = outcome, 0
    return run


async def _read_pages(pdf: bytes, numbers: tuple[int, ...], reader: PageReader) -> PagesRead:
    lines: dict[int, PageLines] = {}
    for number in numbers[:OCR_PAGE_CAP]:
        try:
            page = await asyncio.to_thread(page_pdf, pdf, number)
            lines[number] = await reader.read_page(page)
        except (DocumentUnreadable, OcrRefused):
            continue
    return PagesRead(lines, tuple(number for number in numbers if number not in lines))
