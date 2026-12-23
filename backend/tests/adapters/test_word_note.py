from __future__ import annotations

from io import BytesIO

import pytest
from pypdf import PdfReader

from app.adapters.pdf_text import read_pdf_text
from app.adapters.word_note import MAX_UNPACKED_BYTES, WordRefused, word_note_pdf
from tests.word_documents import (
    DOCM_MAIN_TYPE,
    LEGACY_DOC,
    PROTECTED_DOCX,
    VISIT_DOCX_BLOCKS,
    docx_bytes,
    docx_of,
    last_section,
    new_page_paragraph,
    page_break,
    paragraph,
    section_end,
    zip_bytes,
)

BODY_IN_ORDER = [
    "Patient: REYES, MARISOL DOB: 03/14/1959",
    "Date of service: 11/24/2026 Place of service: 11",
    "Rendering provider: Elena Varga MD NPI 1234567893",
    "Vital",
    "Value",
    "Blood pressure",
    "128/82",
    "Pulse",
    "72",
    "Assessment: hypertension, stable. Continue lisinopril 10 mg daily.",
]
PART_LIMIT = 16 * 1024 * 1024


def _lines(pdf: bytes) -> list[str]:
    return [line.strip() for line in read_pdf_text(pdf).text.splitlines() if line.strip()]


def test_a_word_note_becomes_a_pdf_with_its_paragraphs_and_table_cells_in_document_order():
    pdf = word_note_pdf(docx_bytes(VISIT_DOCX_BLOCKS))

    assert pdf.startswith(b"%PDF")
    words, start = " ".join(read_pdf_text(pdf).text.split()), 0
    for piece in BODY_IN_ORDER:
        start = words.index(piece, start) + len(piece)


def test_headers_and_footers_appear_once_around_the_body():
    edges = {"header1": "Lakeside Clinic", "header2": "Lakeside Clinic", "footer1": "Confidential visit record"}
    lines = _lines(word_note_pdf(docx_bytes(VISIT_DOCX_BLOCKS, edges=edges)))

    assert lines.count("Lakeside Clinic") == 1
    assert lines.count("Confidential visit record") == 1
    assert lines.index("Lakeside Clinic") < lines.index(BODY_IN_ORDER[0])
    assert lines.index("Confidential visit record") > lines.index(BODY_IN_ORDER[-1])


ANA, BEN = "Patient: Ana Cole", "Patient: Ben Hart"


@pytest.mark.parametrize(
    ("body", "pages"),
    [
        ((paragraph(ANA), page_break(), paragraph(BEN)), [[ANA], [BEN]]),
        ((paragraph(ANA), new_page_paragraph(BEN)), [[ANA], [BEN]]),
        ((section_end(ANA), paragraph(BEN), last_section("nextPage")), [[ANA], [BEN]]),
        ((page_break(), paragraph(ANA), page_break(), page_break(), paragraph(BEN), page_break()), [[ANA], [BEN]]),
        ((paragraph(ANA), new_page_paragraph(BEN, "0")), [[ANA, BEN]]),
        ((section_end(ANA), paragraph(BEN), last_section("continuous")), [[ANA, BEN]]),
    ],
)
def test_a_page_starts_where_the_word_file_starts_one_and_no_page_is_empty(body, pages):
    found = PdfReader(BytesIO(word_note_pdf(docx_of(*body)))).pages

    assert [[name for name in (ANA, BEN) if name in page.extract_text()] for page in found] == pages


def test_the_same_word_file_always_gives_the_same_pdf_so_a_second_upload_is_a_duplicate():
    data = docx_bytes(VISIT_DOCX_BLOCKS)
    assert word_note_pdf(data) == word_note_pdf(data)


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (LEGACY_DOC, "is an older Office file such as .doc; save it as .docx or PDF"),
        (PROTECTED_DOCX, "is password protected; save it without a password"),
        (zip_bytes({"notes.txt": b"Follow-up visit."}), "is not a Word (.docx) document"),
        (b"PK\x03\x04 not really a zip", "is not a Word (.docx) document"),
        (docx_bytes(VISIT_DOCX_BLOCKS, main_type=DOCM_MAIN_TYPE), "contains macros; save it as a plain .docx"),
        (
            docx_bytes(VISIT_DOCX_BLOCKS, extra={"word/vbaProject.bin": b"macro"}),
            "contains macros; save it as a plain .docx",
        ),
        (docx_bytes([]), "has no text"),
    ],
    ids=["doc", "password", "renamed-zip", "broken-zip", "docm", "vba-part", "empty"],
)
def test_a_file_that_is_not_a_plain_word_document_is_refused_with_its_reason(data, message):
    with pytest.raises(WordRefused) as refused:
        word_note_pdf(data)
    assert str(refused.value) == message


def test_a_file_that_unpacks_past_the_limit_is_refused_before_it_is_read():
    padded = docx_bytes(VISIT_DOCX_BLOCKS, extra={"word/media/padding.bin": bytes(MAX_UNPACKED_BYTES)})

    assert len(padded) < 1024 * 1024
    with pytest.raises(WordRefused, match="^is too large once unpacked$"):
        word_note_pdf(padded)


def test_a_document_part_larger_than_the_part_limit_is_refused():
    with pytest.raises(WordRefused, match="^is too large once unpacked$"):
        word_note_pdf(docx_bytes(["a" * (PART_LIMIT + 1)]))
