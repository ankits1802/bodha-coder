from __future__ import annotations

import pytest

from app.core.config import get_settings
from app.core.errors import Invalid
from app.services.note_files import is_note_file, note_file
from tests.fakes import text_pdf
from tests.word_documents import LEGACY_DOC, VISIT_DOCX_BLOCKS, docx_bytes

WORD_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def test_a_pdf_is_kept_as_it_is_with_no_original():
    pdf = text_pdf("Follow-up visit.")
    found = note_file("visit.pdf", pdf)
    assert (found.pdf, found.original) == (pdf, None)


def test_a_word_note_is_set_into_a_pdf_and_its_original_is_kept():
    word = docx_bytes(VISIT_DOCX_BLOCKS)
    found = note_file("visit.docx", word)
    assert found.pdf.startswith(b"%PDF")
    assert found.original == word


@pytest.mark.parametrize(
    ("name", "data", "message"),
    [
        ("notes.txt", b"plain text", "notes.txt is not a PDF or a Word (.docx) file"),
        ("scan.doc", LEGACY_DOC, "scan.doc is an older Office file such as .doc; save it as .docx or PDF"),
        ("scan.docx", b"PK\x03\x04 broken", "scan.docx is not a Word (.docx) document"),
    ],
)
def test_anything_else_is_refused_naming_the_file(name, data, message):
    with pytest.raises(Invalid) as refused:
        note_file(name, data)
    assert refused.value.message == message


def test_a_word_file_over_the_upload_size_is_refused_before_it_is_unpacked(monkeypatch):
    monkeypatch.setattr(get_settings(), "max_upload_mb", 0)
    with pytest.raises(Invalid) as refused:
        note_file("visit.docx", docx_bytes(VISIT_DOCX_BLOCKS))
    assert refused.value.message == "visit.docx is larger than 0 MB"


@pytest.mark.parametrize(
    ("name", "content_type", "expected"),
    [
        ("visit.pdf", "", True),
        ("VISIT.DOCX", "", True),
        ("attachment", "application/pdf", True),
        ("attachment", WORD_TYPE, True),
        ("visit.doc", "application/msword", False),
        ("visit.docm", "application/vnd.ms-word.document.macroEnabled.12", False),
        ("logo.png", "image/png", False),
    ],
)
def test_note_files_are_known_by_name_or_type(name, content_type, expected):
    assert is_note_file(name, content_type) is expected
