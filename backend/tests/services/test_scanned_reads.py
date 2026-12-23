from __future__ import annotations

from dataclasses import replace

from app.adapters.fake_ocr import FakePageReader
from app.adapters.ocr import OcrUnavailable, PageLines
from app.ai.contracts import PdfLayer, ReviewInputs
from app.ai.review import review_note
from app.services.scanned_reads import read_every_page, reading_scans
from tests.ai.answers import NOTE, as_text, full_answer, review_inputs
from tests.fakes import NOTE_TEXT, FakeModelClient
from tests.scans import SCAN_LINES, scanned_pdf

PAGE_WORDS = "Blood pressure\n150/90"
UNWRITTEN = "Total time 45 minutes on the date of the encounter."


def _typed_then_scanned() -> ReviewInputs:
    inputs = review_inputs(note_text=NOTE, pdf=scanned_pdf([NOTE_TEXT, None]))
    return replace(inputs, pdf_layer=PdfLayer((NOTE, ""), (2,)))


def _timed_answer() -> str:
    answer = full_answer()
    answer["em"].update(basis="Time", time_minutes=45, time_quote=UNWRITTEN)
    return as_text(answer)


async def test_a_quote_from_a_scanned_page_is_checked_against_the_page_reader_s_words_not_a_model_transcript():
    client = FakeModelClient([_timed_answer()])
    inputs = _typed_then_scanned()

    report = (await reading_scans(review_note, FakePageReader(SCAN_LINES))(client, inputs)).report

    [reviewing] = client.calls
    assert "extracted_text" not in reviewing.requested_parts()
    assert f"<clinical_note>\n{NOTE}\n{PAGE_WORDS}\n</clinical_note>" in reviewing.prompt
    assert report.extracted_text == f"{NOTE}\n{PAGE_WORDS}"
    assert report.em is not None and (report.em.time_minutes, report.em.time_quote) == (None, "")


async def test_a_scan_the_page_reader_reads_whole_keeps_its_words_as_the_note_text_without_a_transcript_call():
    client = FakeModelClient([as_text(full_answer())])
    inputs = replace(review_inputs(note_text=None, pdf=scanned_pdf([None, None])), pdf_layer=PdfLayer(("", "")))

    report = (await reading_scans(review_note, FakePageReader(SCAN_LINES))(client, inputs)).report

    assert len(client.calls) == 1
    assert report.extracted_text == f"{PAGE_WORDS}\n{PAGE_WORDS}"


async def test_pages_the_page_reader_finds_no_words_on_are_still_transcribed_by_gemini():
    client = FakeModelClient([as_text({"extracted_text": "[Page 2]\nSeen today."}), as_text(full_answer())])
    inputs = _typed_then_scanned()

    report = (await reading_scans(review_note, FakePageReader())(client, inputs)).report

    assert [call.requested_parts() == {"extracted_text"} for call in client.calls] == [True, False]
    assert report.extracted_text == f"{NOTE}\nSeen today."


class BusyOncePageReader(FakePageReader):
    busy = True

    async def read_page(self, page_pdf: bytes) -> PageLines:
        if self.busy:
            self.busy = False
            raise OcrUnavailable("page reading is busy")
        return await super().read_page(page_pdf)


async def test_the_pages_left_when_page_reading_was_busy_are_read_in_the_next_round():
    pdf = scanned_pdf([None] * 6)

    read = await read_every_page(pdf, (1, 2, 3, 4, 5, 6), BusyOncePageReader(SCAN_LINES), seconds=60, wait=0)

    assert read == dict.fromkeys(range(1, 7), PAGE_WORDS)
