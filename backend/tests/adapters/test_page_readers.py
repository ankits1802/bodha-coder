from dataclasses import dataclass, field
from typing import Any

import pytest
from botocore.exceptions import ClientError, EndpointConnectionError
from pydantic import ValidationError

from app.adapters.fake_ocr import FakePageReader
from app.adapters.ocr import MAX_PAGE_BYTES, OcrRefused, OcrUnavailable, PageReader
from app.adapters.ocr_readers import build_page_reader
from app.adapters.pdf_pages import page_pdf, pdf_pages
from app.adapters.textract_ocr import TextractPageReader, page_lines
from app.core.config import Settings
from app.core.errors import Invalid, Unavailable
from tests.fakes import NOTE_TEXT
from tests.scans import BLOOD, PRESSURE, READING, SCAN_LINES, page_widths, scan_width, scanned_pdf

PAGE = scanned_pdf([None])
TWO_PAGES = scanned_pdf([None, None])


def _box(left: float, top: float, width: float, height: float) -> dict[str, Any]:
    return {"BoundingBox": {"Left": left, "Top": top, "Width": width, "Height": height}}


BLOCKS = [
    {"BlockType": "PAGE", "Id": "p", "Relationships": [{"Type": "CHILD", "Ids": ["l1", "l2"]}]},
    {
        "BlockType": "LINE",
        "Id": "l1",
        "Text": "Blood pressure",
        "Relationships": [{"Type": "CHILD", "Ids": ["w1", "w2"]}],
    },
    {"BlockType": "LINE", "Id": "l2", "Text": "150/90", "Relationships": [{"Type": "CHILD", "Ids": ["w3"]}]},
    {"BlockType": "WORD", "Id": "w1", "Text": "Blood", "Geometry": _box(0.1, 0.2, 0.08, 0.02)},
    {"BlockType": "WORD", "Id": "w2", "Text": "pressure", "Geometry": _box(0.19, 0.2, 0.12, 0.02)},
    {"BlockType": "WORD", "Id": "w3", "Text": "150/90", "Geometry": _box(0.1, 0.23, 0.09, 0.02)},
]


@dataclass
class FakeTextract:
    blocks: list[dict[str, Any]] = field(default_factory=lambda: list(BLOCKS))
    error: Exception | None = None
    documents: list[bytes] = field(default_factory=list)

    def detect_document_text(self, *, Document: dict[str, bytes]) -> dict[str, Any]:
        self.documents.append(Document["Bytes"])
        if self.error is not None:
            raise self.error
        return {"DocumentMetadata": {"Pages": 1}, "Blocks": self.blocks}


def _refusal(code: str) -> ClientError:
    return ClientError({"Error": {"Code": code, "Message": "refused"}}, "DetectDocumentText")


def _readers() -> list[PageReader]:
    return [FakePageReader(SCAN_LINES), TextractPageReader("us-east-1", client=FakeTextract())]


@pytest.mark.parametrize("reader", _readers(), ids=["fake", "textract"])
async def test_every_reader_reads_one_page_into_lines_of_words_with_page_fractions(reader: PageReader):
    assert await reader.read_page(PAGE) == SCAN_LINES


@pytest.mark.parametrize("reader", _readers(), ids=["fake", "textract"])
async def test_every_reader_refuses_more_than_one_page_or_a_page_too_large(reader: PageReader):
    with pytest.raises(OcrRefused, match="one page is read at a time, not 2"):
        await reader.read_page(TWO_PAGES)
    with pytest.raises(OcrRefused, match="bytes is not read"):
        await reader.read_page(b"%PDF" + b"0" * MAX_PAGE_BYTES)
    with pytest.raises(OcrRefused, match="not a readable PDF"):
        await reader.read_page(b"not a pdf")


async def test_the_fake_keeps_each_page_it_was_sent():
    reader = FakePageReader()
    assert await reader.read_page(PAGE) == ()
    assert reader.pages == [PAGE]
    assert reader.name == "fake"


async def test_textract_is_sent_the_page_bytes_and_named():
    textract = FakeTextract()
    reader = TextractPageReader("us-east-1", client=textract)
    await reader.read_page(PAGE)
    assert textract.documents == [PAGE]
    assert reader.name == "textract"


@pytest.mark.parametrize(
    "code",
    ["BadDocumentException", "UnsupportedDocumentException", "DocumentTooLargeException"],
)
async def test_a_page_textract_cannot_read_is_refused_for_good(code: str):
    reader = TextractPageReader("us-east-1", client=FakeTextract(error=_refusal(code)))
    with pytest.raises(OcrRefused, match=code) as refused:
        await reader.read_page(PAGE)
    assert isinstance(refused.value, Invalid)


@pytest.mark.parametrize(
    "error",
    [
        _refusal("ThrottlingException"),
        _refusal("ProvisionedThroughputExceededException"),
        _refusal("AccessDeniedException"),
        _refusal("InternalServerError"),
        _refusal("InvalidParameterException"),
        EndpointConnectionError(endpoint_url="https://textract.us-east-1.amazonaws.com"),
    ],
)
async def test_a_textract_outage_or_missing_permission_is_unavailable_and_tried_again_later(error: Exception):
    reader = TextractPageReader("us-east-1", client=FakeTextract(error=error))
    with pytest.raises(OcrUnavailable) as unavailable:
        await reader.read_page(PAGE)
    assert isinstance(unavailable.value, Unavailable)


def test_textract_words_keep_reading_order_by_line_and_stay_inside_the_page():
    edge = {"BlockType": "WORD", "Id": "w4", "Text": "Plan", "Geometry": _box(-0.01, 0.98, 0.2, 0.05)}
    line = {"BlockType": "LINE", "Id": "l3", "Relationships": [{"Type": "CHILD", "Ids": ["w4", "missing"]}]}
    blank = {"BlockType": "LINE", "Id": "l4", "Relationships": [{"Type": "CHILD", "Ids": ["w5"]}]}
    space = {"BlockType": "WORD", "Id": "w5", "Text": " ", "Geometry": _box(0.5, 0.5, 0.01, 0.01)}
    lines = page_lines([*BLOCKS, edge, line, blank, space])
    assert lines[:2] == ((BLOOD, PRESSURE), (READING,))
    assert [(word.text, word.left, word.top, word.width, word.height) for word in lines[2]] == [
        ("Plan", 0.0, 0.98, 0.2, 0.05)
    ]
    assert len(lines) == 3


def test_an_answer_textract_did_not_shape_as_documented_is_unavailable():
    with pytest.raises(OcrUnavailable):
        page_lines(
            [
                {"BlockType": "LINE", "Id": "l", "Relationships": [{"Type": "CHILD", "Ids": ["w"]}]},
                {"BlockType": "WORD", "Id": "w", "Text": "x"},
            ]
        )


def test_pages_with_under_100_characters_of_text_are_the_ones_without_text():
    pdf = scanned_pdf([None, NOTE_TEXT, "Signed by Dr. Lee", None])
    found = pdf_pages(pdf)
    assert (found.count, found.without_text) == (4, (1, 3, 4))
    assert page_widths([page_pdf(pdf, 1), page_pdf(pdf, 4)]) == [scan_width(1), scan_width(4)]
    with pytest.raises(ValueError, match="no page 5"):
        page_pdf(pdf, 5)


def _settings(**values: Any) -> Settings:
    base = {"secret_key": "test-only-secret-key-that-is-long-enough-000", "s3_bucket": "test-bucket", "_env_file": None}
    return Settings(**{**base, **values})


def test_settings_refuse_the_fake_reader_in_production_and_default_to_textract():
    with pytest.raises(ValidationError, match="OCR_BACKEND=fake is refused"):
        _settings(ocr_backend="fake")
    assert _settings().ocr_backend == "textract"
    assert _settings(ocr_backend="fake", app_environment="staging").ocr_backend == "fake"


def test_the_worker_builds_the_reader_its_settings_name():
    assert isinstance(build_page_reader(_settings(ocr_backend="fake", app_environment="development")), FakePageReader)
    assert isinstance(build_page_reader(_settings(s3_region="us-east-2")), TextractPageReader)
