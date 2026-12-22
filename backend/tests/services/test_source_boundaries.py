from __future__ import annotations

import json
from datetime import date

import pytest

from app.ai.note_boundaries import PageAnswer, QuotedValue, read_page_answers, windows
from app.services.source_boundaries import proposed_split

TODAY = date(2026, 12, 22)


def said(value: str) -> QuotedValue:
    return QuotedValue(value=value, quote=value)


def page(number: int, note: int, patient: str = "", day: str = "", **more: object) -> PageAnswer:
    kind = more.pop("kind", "note")
    return PageAnswer(page=number, kind=kind, note=note, patient=said(patient), serviceDate=said(day), **more)


def test_long_files_are_read_in_windows_that_share_five_pages():
    assert windows(1) == (range(1, 2),)
    assert windows(40) == (range(1, 41),)
    assert windows(41) == (range(1, 41), range(36, 42))
    assert windows(75) == (range(1, 41), range(36, 76))
    assert windows(76) == (range(1, 41), range(36, 76), range(71, 77))


def test_a_file_without_pages_is_refused():
    with pytest.raises(ValueError, match="at least one page"):
        windows(0)


@pytest.mark.parametrize("numbers", [[1], [1, 1], [1, 2, 3], [1, 2, 2]])
def test_an_answer_must_hold_every_page_once(numbers: list[int]):
    text = json.dumps({"pages": [{"page": number, "kind": "note", "note": 1} for number in numbers]})
    assert read_page_answers(text, {1: "first", 2: "second"}) is None


def test_a_value_whose_words_are_on_another_page_is_dropped():
    records = [
        {"page": 2, "kind": "note", "note": 1, "patient": {"value": "Ana Cole", "quote": "Patient: Ana Cole"}},
        {"page": 1, "kind": "note", "note": 1, "patient": {"value": "Ana Cole", "quote": "Patient: Ana Cole"}},
    ]
    found = read_page_answers(json.dumps({"pages": records}), {1: "Patient: Ana Cole", 2: "Plan continues"})
    assert found is not None
    assert [(item.page, item.patient.value) for item in found] == [(1, "Ana Cole"), (2, "")]


def test_notes_of_two_patients_and_a_cover_page_are_proposed():
    reading = [
        page(1, 0, kind="cover"),
        page(2, 1, "Ana Cole", "2026-11-20"),
        page(3, 1, kind="lab"),
        page(4, 2, "Ben Hart", "2026-11-20"),
    ]
    split = proposed_split([reading], today=TODAY)
    assert split.left_out == (1,)
    assert [(note.pages, note.patient, note.service_date) for note in split.notes] == [
        ((2, 3), "Ana Cole", date(2026, 11, 20)),
        ((4,), "Ben Hart", date(2026, 11, 20)),
    ]
    assert not split.needs_check


def test_a_note_that_crosses_two_windows_stays_one_note():
    first = [page(1, 1, "Ana Cole", "2026-11-20"), page(2, 2, "Ben Hart", "2026-11-20"), page(3, 2)]
    second = [page(2, 1, "Ben Hart", "2026-11-20"), page(3, 1), page(4, 1), page(5, 2, "Cy Dunn", "2026-11-20")]
    split = proposed_split([first, second], today=TODAY)
    assert [note.pages for note in split.notes] == [(1,), (2, 3, 4), (5,)]
    assert not split.needs_check


def test_windows_that_disagree_on_a_shared_page_need_a_person():
    first = [page(1, 1, "Ana Cole", "2026-11-20"), page(2, 1), page(3, 1)]
    second = [page(2, 1), page(3, 2, "Ben Hart", "2026-11-21"), page(4, 2)]
    split = proposed_split([first, second], today=TODAY)
    assert "readings_differ" in split.notes[0].problems


@pytest.mark.parametrize("left_out_first", [True, False])
def test_a_page_only_one_window_leaves_out_stays_in_its_note(left_out_first: bool):
    without = [page(1, 1, "Ana Cole", "2026-11-20"), page(2, 0, kind="other")]
    within = [page(1, 1, "Ana Cole", "2026-11-20"), page(2, 1)]
    readings = [without, within] if left_out_first else [within, without]
    split = proposed_split(readings, today=TODAY)
    assert split.left_out == ()
    assert [(note.pages, note.problems) for note in split.notes] == [((1, 2), ("readings_differ",))]


@pytest.mark.parametrize(
    ("reading", "problem"),
    [
        ([page(1, 1, "Ana Cole", "2026-11-20", secondNote=True)], "shared_page"),
        ([page(1, 1, "Ana Cole"), page(2, 2, "Ben Hart"), page(3, 1)], "pages_apart"),
        ([page(1, 1, "Ana Cole"), page(2, 1, "Ben Hart", kind="lab")], "other_patient"),
    ],
)
def test_a_note_that_cannot_be_cut_cleanly_needs_a_person(reading: list[PageAnswer], problem: str):
    assert proposed_split([reading], today=TODAY).notes[0].problems == (problem,)


@pytest.mark.parametrize(
    ("patient", "day", "asked"),
    [
        ("Ana Cole", "2026-11-20", True),
        ("Ana Cole", "2026-11-21", False),
        ("Ana Cole", "", True),
        ("", "2026-11-21", True),
        ("Ben Hart", "2026-11-20", False),
    ],
)
def test_two_notes_that_may_be_one_visit_are_asked_about(patient: str, day: str, asked: bool):
    reading = [page(1, 1, "Ana Cole", "2026-11-20"), page(2, 2, patient, day)]
    second = proposed_split([reading], today=TODAY).notes[1]
    assert ("same_visit" in second.problems) is asked


def test_a_day_still_to_come_is_not_a_date_of_service():
    reading = [page(1, 1, "Ana Cole", "2027-01-04")]
    assert proposed_split([reading], today=TODAY).notes[0].service_date is None
