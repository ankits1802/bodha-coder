from __future__ import annotations

from app.ai.contracts import PdfLayer
from app.ai.page_transcripts import marked_pages, page_markers, with_transcribed_pages

LAYER = PdfLayer(("Office visit. Type 2 diabetes.", "", "Electronically signed", "Fax 4 of 4"), (2, 4))


def test_each_transcribed_page_takes_the_place_of_its_page_and_a_page_with_no_words_keeps_its_text_layer():
    transcript = "[Page 2]\nA1c 9.1. Increase metformin.\nCPT coded - 99214\n[Page 4]\n"
    assert with_transcribed_pages(LAYER, transcript) == (
        "Office visit. Type 2 diabetes.\nA1c 9.1. Increase metformin.\nCPT coded - 99214\nElectronically signed\n"
        "Fax 4 of 4"
    )


def test_words_before_the_first_marker_go_with_that_page_and_a_page_the_pdf_lacks_goes_last():
    transcript = "Handwritten:\n[Page 4]\nWound 2 x 3 cm\n[Page 9]\nStray line\n  [Page 4]  \nDressing changed"
    assert with_transcribed_pages(LAYER, transcript) == (
        "Office visit. Type 2 diabetes.\n\nElectronically signed\nFax 4 of 4\nHandwritten:\nWound 2 x 3 cm\n"
        "Dressing changed\nStray line"
    )


def test_a_page_whose_own_text_is_in_its_transcription_is_not_written_twice():
    layer = PdfLayer(("Office visit.", "Electronically signed by Elena Varga, MD"), (2,))
    transcript = "[Page 2]\nPlan reviewed.\nElectronically  signed by Elena Varga, MD"
    assert with_transcribed_pages(layer, transcript) == (
        "Office visit.\nPlan reviewed.\nElectronically  signed by Elena Varga, MD"
    )


def test_a_transcript_without_markers_follows_the_text_layer():
    assert with_transcribed_pages(LAYER, " A1c 9.1 \n") == (
        "Office visit. Type 2 diabetes.\n\nElectronically signed\nFax 4 of 4\nA1c 9.1"
    )


def test_markers_are_listed_and_found_in_page_order():
    assert page_markers((2, 4)) == "[Page 2], [Page 4]"
    assert marked_pages("see [Page 4] and [Page 2], then [Page 4]") == (2, 4)
