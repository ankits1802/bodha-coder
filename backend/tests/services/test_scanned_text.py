from __future__ import annotations

from time import monotonic

from app.adapters.fake_ocr import FakePageReader
from app.adapters.ocr import OcrUnavailable, PageLines
from app.services.scanned_text import PageScanner, pages_to_scan, with_scanned_text
from tests.fakes import NOTE_TEXT
from tests.scans import SCAN_LINES, scanned_pdf

CPT_LINE = "CPT coded - 99214"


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
    out_of_time = await with_scanned_text(pdf, ("", ""), PageScanner(late, ends_at=monotonic() - 1))
    assert unavailable == ("", CPT_LINE)
    assert (out_of_time, late.pages) == (("", ""), [])


async def test_without_a_page_reader_no_page_is_scanned():
    assert await with_scanned_text(b"never opened", ("",), None) == ("",)
