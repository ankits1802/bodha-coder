from __future__ import annotations

import pytest

from app.core.config import get_settings
from app.core.errors import Invalid
from app.services import note_files
from app.services.note_files import is_note_file, megabytes, note_file, page_texts, readable_page_texts
from tests.fakes import NOTE_TEXT, text_pdf
from tests.large_notes import protected_pdf, secured_pdf, sized_pdf, unmappable_pdf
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
    assert refused.value.message.startswith("visit.docx is too large: ")
    assert refused.value.message.endswith(" MB, limit 0 MB")


def test_a_word_file_whose_pdf_is_over_the_limit_names_its_own_size_before_the_pdf_size(monkeypatch):
    monkeypatch.setattr(get_settings(), "max_upload_mb", 1)
    monkeypatch.setattr(note_files, "word_note_pdf", lambda data: sized_pdf(21))
    word = docx_bytes(VISIT_DOCX_BLOCKS)
    with pytest.raises(Invalid) as refused:
        note_file("visit.docx", word)
    assert refused.value.message == f"visit.docx is too large: {megabytes(len(word))}, 2.1 MB as a PDF, limit 1 MB"
    assert len(word) < 1024 * 1024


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


@pytest.mark.parametrize(
    ("size", "shown"),
    [
        (1, "0.1 MB"),
        (1024 * 1024, "1 MB"),
        (1024 * 1024 + 1, "1.1 MB"),
        (52 * 1024 * 1024, "52 MB"),
        (40 * 1024 * 1024 + 200 * 1024, "40.2 MB"),
    ],
)
def test_a_size_is_shown_in_tenths_of_a_megabyte_rounded_up(size, shown):
    assert megabytes(size) == shown


def test_a_file_over_the_limit_names_its_size_and_the_limit(monkeypatch):
    monkeypatch.setattr(get_settings(), "max_upload_mb", 1)
    with pytest.raises(Invalid) as refused:
        note_file("scan.pdf", sized_pdf(21))
    assert refused.value.message == "scan.pdf is too large: 2.1 MB, limit 1 MB"


def test_the_pages_of_a_password_protected_pdf_are_refused_in_plain_words():
    with pytest.raises(Invalid) as refused:
        readable_page_texts("locked.pdf", protected_pdf())
    assert refused.value.message == "locked.pdf is password protected; save it without a password"


def test_the_pages_of_a_pdf_secured_only_against_changes_are_read():
    assert [page.strip() for page in readable_page_texts("secured.pdf", secured_pdf())] == [NOTE_TEXT]


def test_a_pdf_the_reader_cannot_finish_is_refused_as_unreadable_and_has_no_pages_for_intake():
    with pytest.raises(Invalid) as refused:
        readable_page_texts("broken.pdf", unmappable_pdf())
    assert refused.value.message == "broken.pdf is not a readable PDF"
    assert page_texts(unmappable_pdf()) == ()
