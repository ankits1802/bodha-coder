from __future__ import annotations

import pytest

from app.adapters.pdf_pages import page_count, pdf_layer, pdf_pages
from app.adapters.pdf_text import (
    DocumentProtected,
    DocumentUnreadable,
    read_page_texts,
    read_pdf_text,
)
from tests.batches import pages_pdf
from tests.fakes import NOTE_TEXT
from tests.large_notes import protected_pdf, secured_pdf, unmappable_pdf
from tests.scans import pictured_pdf, scanned_pdf

FIRST = ["12/5/25, 3:41 PM", "Visit summary", "Assessment and plan: continue the current care plan."]
SECOND = ["Electronically signed by the attending provider", "Page 2 of 2"]


def test_each_page_keeps_its_own_lines():
    pages = read_page_texts(pages_pdf([FIRST, SECOND]))

    assert [page.splitlines() for page in pages] == [FIRST, SECOND]


def test_a_pdf_with_almost_no_text_has_no_text_layer():
    document = read_pdf_text(pages_pdf([["Page 1"]]))

    assert document.text == "Page 1"
    assert document.has_text_layer is False


def test_a_file_that_is_not_a_pdf_is_refused():
    with pytest.raises(DocumentUnreadable):
        read_page_texts(b"not a pdf at all")


def test_a_pdf_secured_only_against_changes_opens_without_a_password():
    secured = secured_pdf()

    assert [page.strip() for page in read_page_texts(secured)] == [NOTE_TEXT]
    assert (read_pdf_text(secured).text, page_count(secured), pdf_pages(secured).count) == (NOTE_TEXT, 1, 1)


@pytest.mark.parametrize("read", [read_page_texts, read_pdf_text, page_count])
def test_a_pdf_that_needs_a_password_to_open_is_refused_as_protected_also_when_its_pages_are_counted(read):
    with pytest.raises(DocumentProtected):
        read(protected_pdf())


@pytest.mark.parametrize("read", [read_page_texts, read_pdf_text, pdf_pages])
def test_a_page_the_pdf_reader_cannot_finish_refuses_only_that_file_as_unreadable(read):
    with pytest.raises(DocumentUnreadable) as refused:
        read(unmappable_pdf())
    assert not isinstance(refused.value, DocumentProtected)


def test_a_page_is_scanned_when_it_has_a_picture_and_almost_no_text():
    layer = pdf_layer(pictured_pdf([NOTE_TEXT, None, "Signed by the provider", None]))

    assert layer.scanned == (2, 4)
    assert [page.strip() for page in layer.pages] == [NOTE_TEXT, "", "Signed by the provider", ""]
    assert layer.text.startswith(NOTE_TEXT) and layer.text.endswith("Signed by the provider")


def test_a_blank_page_without_a_picture_is_not_scanned():
    assert pdf_layer(scanned_pdf([NOTE_TEXT, None])).scanned == ()
