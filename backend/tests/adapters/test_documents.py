from __future__ import annotations

import pytest

from app.adapters import documents, pdf_text
from app.adapters.note_pdf import text_note_pdf
from app.adapters.pdf_pages import pdf_layer, pdf_pages
from app.adapters.pdf_text import DocumentProtected, DocumentTooLong, DocumentUnreadable, read_page_texts
from app.adapters.pdf_writer import PARAGRAPH_CHARACTERS, PARAGRAPH_LINES, bounded_texts
from app.adapters.word_note import WordRefused, word_note_pdf
from tests.fakes import NOTE_TEXT
from tests.large_notes import blank_pages_pdf, long_text_pdf, protected_pdf
from tests.scans import page_widths, pictured_pdf, scan_width, scanned_pdf
from tests.word_documents import LEGACY_DOC, VISIT_DOCX_BLOCKS, docx_bytes

LONG_NOTE = "\n\n".join(f"Paragraph {number}. {NOTE_TEXT}" for number in range(1, 61))


async def test_a_file_reads_the_same_in_its_own_process_as_in_this_one():
    pdf = pictured_pdf([NOTE_TEXT, None])
    word = docx_bytes(VISIT_DOCX_BLOCKS)

    assert await documents.page_texts(pdf) == read_page_texts(pdf)
    assert await documents.pdf_layer(pdf) == pdf_layer(pdf)
    assert await documents.pdf_pages(pdf) == pdf_pages(pdf)
    assert await documents.page_count(pdf) == 2
    assert page_widths([await documents.page_pdf(scanned_pdf([None, None]), 2)]) == [scan_width(2)]
    assert await documents.word_pdf(word) == word_note_pdf(word)
    assert await documents.text_pdf(LONG_NOTE) == text_note_pdf(LONG_NOTE)


async def test_an_html_note_is_set_as_its_visible_text():
    pdf = await documents.text_pdf("<p>Assessment &amp; plan</p><script>hidden()</script>", html=True)
    assert "Assessment & plan" in read_page_texts(pdf)[0]
    assert "hidden" not in read_page_texts(pdf)[0]


async def test_every_refusal_comes_back_as_itself():
    with pytest.raises(DocumentProtected):
        await documents.page_texts(protected_pdf())
    with pytest.raises(WordRefused, match="older Office file"):
        await documents.word_pdf(LEGACY_DOC)
    with pytest.raises(DocumentUnreadable):
        await documents.word_pdf(docx_bytes([(("x",) * 300,) * 2]))
    with pytest.raises(DocumentUnreadable):
        await documents.page_count(b"not a pdf")
    with pytest.raises(ValueError, match="the note has no text"):
        await documents.text_pdf(" ")
    with pytest.raises(ValueError, match="no page 3"):
        await documents.page_pdf(scanned_pdf([None]), 3)


def test_a_pdf_past_the_page_limit_is_too_long_and_one_at_the_limit_is_read(monkeypatch):
    monkeypatch.setattr(pdf_text, "MAX_PAGES", 3)
    assert len(read_page_texts(blank_pages_pdf(3))) == 3
    for read in (read_page_texts, pdf_layer, pdf_pages):
        with pytest.raises(DocumentTooLong, match="4 pages, limit 3"):
            read(blank_pages_pdf(4))


def test_a_pdf_with_more_text_than_the_limit_is_too_long(monkeypatch):
    monkeypatch.setattr(pdf_text, "MAX_CHARACTERS", 50)
    with pytest.raises(DocumentTooLong, match="over 50 characters"):
        read_page_texts(long_text_pdf(200))


def test_a_long_paragraph_is_cut_at_a_line_or_a_space_and_loses_no_word():
    lines = "\n".join(["blood pressure stable"] * 1_000)
    words = "stable " * 5_000 + "end"
    unbroken = "x" * (2 * PARAGRAPH_CHARACTERS + 5)

    for text in (lines, words):
        parts = bounded_texts(text)
        assert max(map(len, parts)) <= PARAGRAPH_CHARACTERS
        assert " ".join(parts).split() == text.split()
    assert all(part.endswith("stable") for part in bounded_texts(lines))
    assert [len(part) for part in bounded_texts(unbroken)] == [PARAGRAPH_CHARACTERS, PARAGRAPH_CHARACTERS, 5]


def test_a_paragraph_up_to_the_limit_stays_whole_so_its_pdf_does_not_change():
    text = "word " * (PARAGRAPH_CHARACTERS // 5)
    lines = "\n".join(["stable"] * PARAGRAPH_LINES)
    assert (bounded_texts(text), bounded_texts(lines)) == ([text], [lines])
    assert [part.count("stable") for part in bounded_texts(f"{lines}\nstable")] == [PARAGRAPH_LINES, 1]
