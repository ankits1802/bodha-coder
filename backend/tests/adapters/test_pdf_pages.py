from __future__ import annotations

import pytest

from app.adapters.pdf_text import DocumentUnreadable, read_pdf_pages
from tests.batches import pages_pdf

FIRST = ["12/5/25, 3:41 PM", "ChatGPT", "Assessment and plan: continue the current care plan."]
SECOND = ["Electronically signed by the attending provider", "https://chatgpt.com/c/6751a2b3 2/2"]


def test_each_page_keeps_its_own_lines_and_the_pdf_title_is_read():
    document = read_pdf_pages(pages_pdf([FIRST, SECOND], title="ChatGPT"))

    assert [page.splitlines() for page in document.pages] == [FIRST, SECOND]
    assert document.info["Title"] == "ChatGPT"
    assert "ReportLab" in document.info["Producer"]
    assert document.has_text_layer is True


def test_a_pdf_with_almost_no_text_has_no_text_layer():
    document = read_pdf_pages(pages_pdf([["Page 1"]]))

    assert [page.strip() for page in document.pages] == ["Page 1"]
    assert document.has_text_layer is False
    assert document.info["Creator"] == "anonymous"


def test_a_file_that_is_not_a_pdf_is_refused():
    with pytest.raises(DocumentUnreadable):
        read_pdf_pages(b"not a pdf at all")
