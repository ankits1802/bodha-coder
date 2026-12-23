from io import BytesIO

import pytest
from gold_cases import load_gold_set
from pypdf import PdfReader
from split_cases import SEVERAL_SHAPES, SINGLE_SHAPES, SplitCase, build_split_set
from split_scores import report, score

CASE = {
    "id": "SP-001",
    "shape": "with a cover",
    "notes": [[2, 3], [4], [5, 6]],
    "patients": ["Ana Cole", "Ben Hart", "Carla Eklund"],
    "left_out": [1],
}


def _found(notes: list[list[int]], *problems: str, flagged: bool = True) -> dict:
    return {"id": "SP-001", "notes": notes, "problems": list(problems), "flagged": flagged}


@pytest.fixture(scope="module")
def cases() -> list[SplitCase]:
    return build_split_set(load_gold_set())


def test_every_page_of_a_made_file_belongs_to_one_note_or_is_left_out(cases):
    assert {case.shape for case in cases} == {*SEVERAL_SHAPES, *SINGLE_SHAPES}
    for case in cases:
        placed = sorted([page for pages in case.notes for page in pages] + list(case.left_out))
        assert placed == list(range(1, len(PdfReader(BytesIO(case.pdf)).pages) + 1)), case.id
        assert (len(case.notes) == 1) == (case.shape in SINGLE_SHAPES), case.id


def test_the_first_page_of_each_note_names_its_patient(cases):
    for case in cases:
        reader = PdfReader(BytesIO(case.pdf))
        for pages, patient in zip(case.notes, case.patients, strict=True):
            assert patient in reader.pages[pages[0] - 1].extract_text(), case.id


def test_a_file_read_as_it_was_made_is_exact():
    row = score(CASE, _found([[2, 3], [4], [5, 6]]))

    assert (row.exact, row.missed, row.extra, row.pages_wrong, row.mixed_patients) == (True, 0, 0, 0, 0)


def test_two_notes_read_as_one_are_a_missed_start_that_mixes_patients():
    row = score(CASE, _found([[2, 3, 4], [5, 6]]))

    assert (row.exact, row.missed, row.extra, row.pages_wrong, row.mixed_patients) == (False, 1, 0, 1, 1)


def test_a_note_cut_in_two_and_a_cover_kept_are_counted():
    row = score(CASE, _found([[1, 2], [3], [4], [5, 6]]))

    assert (row.exact, row.missed, row.extra, row.pages_wrong, row.mixed_patients) == (False, 0, 1, 2, 0)


def test_the_report_names_a_wrong_split_that_carried_no_warning():
    rows = [score(CASE, _found([[2, 3, 4], [5, 6]])), score(CASE, _found([[2, 3], [4], [5, 6]], "same_visit"))]

    text = report(rows)

    assert "wrong with no warning: 1 (SP-001)" in text
    assert "asked to look though right: 1 of 2" in text
