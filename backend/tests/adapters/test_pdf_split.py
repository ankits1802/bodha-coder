from __future__ import annotations

from io import BytesIO

import pytest
from pypdf import PdfReader

from app.adapters.pdf_split import SplitRefused, split_pdf
from tests.adapters.combined_pdfs import PATIENTS, combined_pdf, everything_in, scan_of


@pytest.mark.parametrize("pages", [(1,), (1, 2), (2, 3), (3, 4), (4,)])
def test_a_split_file_holds_its_own_patients_and_nothing_of_the_others(pages):
    held = everything_in(split_pdf(combined_pdf(), pages))

    for number, patient in enumerate(PATIENTS, start=1):
        assert (patient.encode() in held) == (number in pages), patient
        assert (scan_of(patient) in held) == (number in pages), patient


def test_a_page_keeps_its_text_turn_and_size():
    source = PdfReader(BytesIO(combined_pdf()))
    made = PdfReader(BytesIO(split_pdf(combined_pdf(), (2, 3))))

    assert [page.extract_text() for page in made.pages] == [
        source.pages[1].extract_text(),
        source.pages[2].extract_text(),
    ]
    assert [page.rotation for page in made.pages] == [90, 0]
    assert made.pages[0].mediabox == source.pages[1].mediabox


def test_a_signature_stamp_is_kept_as_it_looks_and_a_link_is_not():
    [mark] = PdfReader(BytesIO(split_pdf(combined_pdf(), (1,)))).pages[0]["/Annots"]

    kept = mark.get_object()
    assert b"SIGNED-ELECTRONICALLY" in kept["/AP"]["/N"].get_object().get_data()
    assert sorted(kept) == ["/AP", "/F", "/Rect", "/Subtype", "/Type"]


def test_the_same_pages_give_the_same_file():
    assert split_pdf(combined_pdf(), (2, 3)) == split_pdf(combined_pdf(), (2, 3))


@pytest.mark.parametrize("broken", [{"layers": True}, {"undrawn_mark": True}])
def test_a_file_that_cannot_be_split_safely_is_refused(broken):
    with pytest.raises(SplitRefused):
        split_pdf(combined_pdf(**broken), (1,))


@pytest.mark.parametrize("pages", [(), (0,), (5,), (2, 2)])
def test_pages_the_file_does_not_have_are_refused(pages):
    with pytest.raises(ValueError, match="page"):
        split_pdf(combined_pdf(), pages)
