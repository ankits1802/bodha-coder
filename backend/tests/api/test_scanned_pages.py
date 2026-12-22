from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import select, update
from sqlalchemy.exc import DBAPIError

from app.adapters import documents
from app.adapters.fake_ocr import FakePageReader
from app.adapters.ocr import OcrUnavailable, PageLines
from app.adapters.pdf_text import DocumentUnreadable
from app.core.db import SessionFactory, exclusive_job
from app.models import Note, OcrRun
from app.schedule import read_scanned_pages_once
from app.services.scanned_pages import OCR_LOCK, OCR_PAGE_CAP, OcrAttempts
from tests.api.review_helpers import access_rows
from tests.builders import practice_with_provider, read_next_note, reviewed_note, upload_note
from tests.fakes import NOTE_TEXT
from tests.scans import SCAN_LINES, SCAN_LINES_JSON, page_widths, scan_width, scanned_pdf
from tests.timing import promptly

SCAN_TEXT = "opened scanned page text"


class UnavailableReader:
    def __init__(self) -> None:
        self.calls = 0

    @property
    def name(self) -> str:
        return "unavailable"

    async def read_page(self, page_pdf: bytes) -> PageLines:
        self.calls += 1
        raise OcrUnavailable("page reading is unavailable (ThrottlingException)")


class FileFetchFails:
    def __init__(self, store: Any, key: str) -> None:
        self._store, self._key = store, key

    def __getattr__(self, name: str) -> Any:
        return getattr(self._store, name)

    async def get(self, key: str) -> bytes:
        if key == self._key:
            raise RuntimeError("the stored file could not be fetched")
        return await self._store.get(key)


async def _two_scanned_notes(harness, icd_catalog) -> tuple[str, str]:
    practice, older = await reviewed_note(harness, icd_catalog)
    await _replaced_and_read(harness, icd_catalog, practice, older, scanned_pdf([None, NOTE_TEXT, None]))
    uploaded = await upload_note(
        harness, practice, file_name="2026-11-25 - QUILL AVERY - 99213 - Progress.pdf", body=f"{NOTE_TEXT} Seen again."
    )
    assert uploaded.status_code == 200, uploaded.text
    await read_next_note(harness, icd_catalog)
    listing = await harness.client.get("/api/notes", headers=practice.admin)
    newer = next(item["id"] for item in listing.json()["items"] if item["id"] != older)
    second_scan = scanned_pdf([None, f"{NOTE_TEXT} Seen again.", None])
    await _replaced_and_read(harness, icd_catalog, practice, newer, second_scan)
    return older, newer


async def _file_key(note_id: str) -> str:
    async with SessionFactory() as db:
        return (await db.get_one(Note, note_id)).file_key


def _words_path(note_id: str) -> str:
    return f"/api/notes/{note_id}/document/words"


async def _replaced_and_read(harness, icd_catalog, practice, note_id: str, pdf: bytes) -> None:
    replaced = await harness.client.post(
        f"/api/notes/{note_id}/document", headers=practice.admin, files={"file": ("scan.pdf", pdf, "application/pdf")}
    )
    assert replaced.status_code == 200, replaced.text
    await read_next_note(harness, icd_catalog)


async def _runs(note_id: str) -> list[tuple[str, str, str | None, int, int]]:
    async with SessionFactory() as db:
        rows = await db.scalars(select(OcrRun).where(OcrRun.note_id == note_id).order_by(OcrRun.created_at))
        return [(run.file_sha256, run.outcome, run.engine, run.pages_read, run.pages_skipped) for run in rows]


async def _file_sha256(note_id: str) -> str:
    async with SessionFactory() as db:
        return (await db.get_one(Note, note_id)).file_sha256


async def test_only_the_pages_without_text_are_sent_one_page_at_a_time(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    await _replaced_and_read(harness, icd_catalog, practice, note_id, scanned_pdf([None, NOTE_TEXT, None]))
    reader = FakePageReader(SCAN_LINES)

    assert await read_scanned_pages_once(harness.store, reader) == 1

    assert page_widths(reader.pages) == [scan_width(1), scan_width(3)]
    assert await _runs(note_id) == [(await _file_sha256(note_id), "read", "fake", 2, 0)]


async def test_a_note_another_worker_is_reading_is_passed_over_and_its_pages_read_once(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    await _replaced_and_read(harness, icd_catalog, practice, note_id, scanned_pdf([None, NOTE_TEXT, None]))
    reader = FakePageReader(SCAN_LINES)

    async with SessionFactory() as holder, exclusive_job(holder, f"{OCR_LOCK}:{note_id}") as held:
        assert held
        assert await promptly(read_scanned_pages_once(harness.store, reader)) == 0
        assert (reader.pages, await _runs(note_id)) == ([], [])

    assert await read_scanned_pages_once(harness.store, reader) == 1
    assert await read_scanned_pages_once(harness.store, reader) == 0
    assert len(reader.pages) == 2
    assert len(await _runs(note_id)) == 1


async def test_a_pdf_with_text_on_every_page_sends_nothing_and_is_not_read_again(harness, icd_catalog):
    _, note_id = await reviewed_note(harness, icd_catalog)
    reader = FakePageReader(SCAN_LINES)

    assert await read_scanned_pages_once(harness.store, reader) == 1
    assert await read_scanned_pages_once(harness.store, reader) == 0

    assert reader.pages == []
    assert await _runs(note_id) == [(await _file_sha256(note_id), "not_needed", None, 0, 0)]


async def test_no_more_than_the_page_cap_is_sent_and_the_rest_are_counted_as_skipped(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    await _replaced_and_read(harness, icd_catalog, practice, note_id, scanned_pdf([None] * (OCR_PAGE_CAP + 2)))
    reader = FakePageReader(SCAN_LINES)

    await read_scanned_pages_once(harness.store, reader)

    assert page_widths(reader.pages) == [scan_width(number) for number in range(1, OCR_PAGE_CAP + 1)]
    assert await _runs(note_id) == [(await _file_sha256(note_id), "read", "fake", OCR_PAGE_CAP, 2)]


async def test_a_replaced_pdf_is_read_again_and_the_earlier_reading_is_kept(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    reader = FakePageReader(SCAN_LINES)
    await read_scanned_pages_once(harness.store, reader)
    first = await _file_sha256(note_id)

    await _replaced_and_read(harness, icd_catalog, practice, note_id, scanned_pdf([None]))
    await read_scanned_pages_once(harness.store, reader)

    assert page_widths(reader.pages) == [scan_width(1)]
    assert await _runs(note_id) == [
        (first, "not_needed", None, 0, 0),
        (await _file_sha256(note_id), "read", "fake", 1, 0),
    ]


async def test_an_unavailable_reader_stops_the_pass_writes_nothing_and_is_tried_again(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    await _replaced_and_read(harness, icd_catalog, practice, note_id, scanned_pdf([None, None]))
    unavailable = UnavailableReader()

    assert await read_scanned_pages_once(harness.store, unavailable) == 0

    assert unavailable.calls == 1
    assert await _runs(note_id) == []
    reader = FakePageReader(SCAN_LINES)
    assert await read_scanned_pages_once(harness.store, reader) == 1
    assert len(reader.pages) == 2


async def test_a_page_that_cannot_be_cut_out_is_skipped_once_and_never_sent_again(harness, icd_catalog, monkeypatch):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    await _replaced_and_read(harness, icd_catalog, practice, note_id, scanned_pdf([None, None]))
    cut = documents.page_pdf

    async def broken_second_page(pdf: bytes, number: int) -> bytes:
        if number == 2:
            raise DocumentUnreadable("broken page")
        return await cut(pdf, number)

    monkeypatch.setattr(documents, "page_pdf", broken_second_page)
    reader = FakePageReader(SCAN_LINES)

    assert await read_scanned_pages_once(harness.store, reader) == 1
    assert await read_scanned_pages_once(harness.store, reader) == 0

    assert page_widths(reader.pages) == [scan_width(1)]
    assert await _runs(note_id) == [(await _file_sha256(note_id), "read", "fake", 1, 1)]


async def test_a_pdf_missing_from_the_store_is_refused_once_and_not_read_again(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    await _replaced_and_read(harness, icd_catalog, practice, note_id, scanned_pdf([None]))
    async with SessionFactory() as db:
        key = (await db.get_one(Note, note_id)).file_key
    harness.store.objects.pop(key)
    reader = FakePageReader(SCAN_LINES)

    assert await read_scanned_pages_once(harness.store, reader) == 1
    assert await read_scanned_pages_once(harness.store, reader) == 0

    assert reader.pages == []
    assert [run[1] for run in await _runs(note_id)] == ["refused"]


async def test_the_words_of_the_current_pdf_are_served_to_its_readers_and_logged(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    await _replaced_and_read(harness, icd_catalog, practice, note_id, scanned_pdf([None, NOTE_TEXT, None]))

    waiting = await harness.client.get(_words_path(note_id), headers=practice.admin)
    assert (waiting.status_code, waiting.json()) == (
        200,
        {"state": "waiting", "pages": [], "unread": 0, "unread_pages": []},
    )
    assert SCAN_TEXT not in [row["action"] for row in await access_rows(harness, practice)]

    await read_scanned_pages_once(harness.store, FakePageReader(SCAN_LINES))
    read = await harness.client.get(_words_path(note_id), headers=practice.admin)

    assert read.status_code == 200, read.text
    assert read.json() == {
        "state": "read",
        "pages": [{"page": 1, "lines": SCAN_LINES_JSON}, {"page": 3, "lines": SCAN_LINES_JSON}],
        "unread": 0,
        "unread_pages": [],
    }
    logged = [row["note_id"] for row in await access_rows(harness, practice) if row["action"] == SCAN_TEXT]
    assert logged == [note_id]


async def test_a_pdf_with_text_answers_that_no_reading_was_needed(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    await read_scanned_pages_once(harness.store, FakePageReader(SCAN_LINES))

    response = await harness.client.get(_words_path(note_id), headers=practice.admin)

    assert response.json() == {"state": "not_needed", "pages": [], "unread": 0, "unread_pages": []}


async def test_another_practice_cannot_read_the_words(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    await _replaced_and_read(harness, icd_catalog, practice, note_id, scanned_pdf([None]))
    await read_scanned_pages_once(harness.store, FakePageReader(SCAN_LINES))
    other = await practice_with_provider(harness, name="Hillcrest", admin_email="admin@hillcrest.example.com")

    response = await harness.client.get(_words_path(note_id), headers=other.admin)

    assert response.status_code == 404
    assert "Blood" not in response.text


async def test_the_database_refuses_to_change_a_reading(harness, icd_catalog):
    _, note_id = await reviewed_note(harness, icd_catalog)
    await read_scanned_pages_once(harness.store, FakePageReader())

    async with SessionFactory() as db:
        with pytest.raises(DBAPIError, match="refused on ocr_runs"):
            await db.execute(update(OcrRun).where(OcrRun.note_id == note_id).values(pages_read=5))


async def test_a_newer_note_whose_pages_keep_failing_rests_so_the_older_note_is_read(harness, icd_catalog):
    older, newer = await _two_scanned_notes(harness, icd_catalog)
    store = FileFetchFails(harness.store, await _file_key(newer))
    attempts = OcrAttempts()
    reader = FakePageReader(SCAN_LINES)

    assert await read_scanned_pages_once(store, reader, attempts=attempts, batch=1) == 0
    assert await read_scanned_pages_once(store, reader, attempts=attempts, batch=1) == 1

    assert await _runs(older) == [(await _file_sha256(older), "read", "fake", 2, 0)]
    assert await _runs(newer) == []


async def test_a_note_that_fails_three_times_is_marked_refused_and_not_tried_again(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    await _replaced_and_read(harness, icd_catalog, practice, note_id, scanned_pdf([None, NOTE_TEXT, None]))
    store = FileFetchFails(harness.store, await _file_key(note_id))
    attempts = OcrAttempts(retry_after=timedelta(0))
    reader = FakePageReader(SCAN_LINES)

    for _ in range(2):
        assert await read_scanned_pages_once(store, reader, attempts=attempts) == 0
    assert await _runs(note_id) == []
    assert await read_scanned_pages_once(store, reader, attempts=attempts) == 0

    assert await _runs(note_id) == [(await _file_sha256(note_id), "refused", None, 0, 0)]
    assert await read_scanned_pages_once(store, reader, attempts=attempts) == 0
    assert reader.pages == []


async def test_a_pass_paused_by_unavailable_page_reading_starts_next_time_from_the_next_note(harness, icd_catalog):
    older, newer = await _two_scanned_notes(harness, icd_catalog)
    attempts = OcrAttempts()

    assert await read_scanned_pages_once(harness.store, UnavailableReader(), attempts=attempts, batch=1) == 0
    assert await read_scanned_pages_once(harness.store, FakePageReader(SCAN_LINES), attempts=attempts, batch=1) == 1

    assert [len(await _runs(older)), len(await _runs(newer))] == [1, 0]
