from __future__ import annotations

import asyncio

from app.adapters.fake_ocr import FakePageReader
from app.adapters.ocr import OcrUnavailable, PageLines
from app.core.deadlines import Deadline
from app.services.scanned_text import PageScanner, page_scanner, pages_to_scan, with_scanned_text
from tests.fakes import NOTE_TEXT
from tests.scans import SCAN_LINES, scanned_pdf
from tests.timing import SteppedClock, promptly

CPT_LINE = "CPT coded - 99214"


class StalledReader:
    name = "stalled"

    def __init__(self) -> None:
        self.started = 0

    async def read_page(self, page_pdf: bytes) -> PageLines:
        self.started += 1
        await asyncio.sleep(60)
        return SCAN_LINES


class UnavailableReader:
    name = "unavailable"

    async def read_page(self, page_pdf: bytes) -> PageLines:
        raise OcrUnavailable("page reading is unavailable")


def test_pages_without_a_text_layer_among_the_first_five_and_the_last_are_scanned():
    pages = ["x" * 100, "", CPT_LINE, "", "", "", "", "   "]
    assert pages_to_scan(pages) == (2, 3, 4, 5, 8)


async def test_a_scanned_page_takes_the_words_read_off_it_and_a_page_with_text_keeps_its_own():
    reader = FakePageReader(SCAN_LINES)
    pages = await with_scanned_text(scanned_pdf([NOTE_TEXT, None]), (NOTE_TEXT, ""), PageScanner(reader))
    assert pages == (NOTE_TEXT, "Blood pressure\n150/90")
    assert len(reader.pages) == 1


async def test_a_page_keeps_its_text_layer_when_page_reading_fails_or_the_time_is_up():
    pdf = scanned_pdf([None, None])
    unavailable = await with_scanned_text(pdf, ("", CPT_LINE), PageScanner(UnavailableReader()))
    late = FakePageReader(SCAN_LINES)
    clock = SteppedClock()
    out_of_time = await with_scanned_text(pdf, ("", ""), PageScanner(late, deadline=Deadline(clock.now - 1, clock)))
    assert unavailable == ("", CPT_LINE)
    assert (out_of_time, late.pages) == (("", ""), [])


async def test_without_a_page_reader_no_page_is_scanned():
    assert await with_scanned_text(b"never opened", ("",), None) == ("",)


async def test_a_page_read_that_starts_near_the_deadline_is_cut_off_at_the_deadline_not_after_its_own_limit():
    clock = SteppedClock()
    stalled = StalledReader()
    scanner = page_scanner(stalled, deadline=Deadline(clock.now + 0.05, clock))

    pages = await promptly(with_scanned_text(scanned_pdf([None]), ("",), scanner))

    assert (pages, stalled.started) == (("",), 1)
