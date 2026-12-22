from __future__ import annotations

import json
from collections import Counter
from datetime import date

import pytest
from load_plan import (
    FILES_PER_REQUEST,
    MARKER,
    chunks,
    details_json,
    file_name,
    note_pdf,
    note_text,
    service_days,
    visit_plan,
)

from app.adapters.pdf_text import read_page_texts
from app.codes.service_dates import service_date_gap

TODAY = date(2026, 12, 16)
PROVIDER = "Loadtest Provider"


def test_service_days_cover_the_whole_months_before_this_one() -> None:
    days = service_days(TODAY, 4)

    assert days[0] == date(2026, 8, 1)
    assert days[-1] == date(2026, 11, 30)
    assert len(days) == len(set(days)) == 122


def test_service_days_cross_a_year_end() -> None:
    days = service_days(date(2027, 2, 3), 4)

    assert (days[0], days[-1]) == (date(2026, 10, 1), date(2027, 1, 31))


def test_service_days_refuse_no_months() -> None:
    with pytest.raises(ValueError) as refused:
        service_days(TODAY, 0)

    assert "at least one month" in str(refused.value)


def test_ten_thousand_visits_spread_evenly_over_four_months() -> None:
    visits = visit_plan(10_000, service_days(TODAY, 4))
    months = Counter(visit.service_date.strftime("%Y-%m") for visit in visits)
    per_day = Counter(visit.service_date for visit in visits)

    assert sorted(months) == ["2026-08", "2026-09", "2026-10", "2026-11"]
    assert min(months.values()) > 2_400
    assert max(per_day.values()) - min(per_day.values()) <= 1


def test_every_visit_is_a_different_patient_to_the_same_visit_check() -> None:
    visits = visit_plan(10_000, service_days(TODAY, 4))
    token_sets = {frozenset(visit.patient.lower().split()) for visit in visits}

    assert len(token_sets) == len(visits)
    assert all(visit.first.isalpha() and visit.last.isalpha() for visit in visits)


def test_every_service_date_has_a_code_set() -> None:
    days = service_days(TODAY, 4)

    assert [day for day in days if service_date_gap(day)] == []


def test_chunks_hold_twenty_five_files_in_date_order() -> None:
    visits = visit_plan(1_000, service_days(TODAY, 4))
    planned = chunks(visits)
    sent = [visit for chunk in planned for visit in chunk.visits]

    assert {len(chunk.visits) for chunk in planned} == {FILES_PER_REQUEST}
    assert len(sent) == len(visits)
    assert sent == sorted(sent, key=lambda visit: (visit.service_date, visit.number))


def test_details_name_each_file_with_its_own_date_and_codes() -> None:
    visits = visit_plan(60, service_days(TODAY, 1))
    chunk = chunks(visits)[1]
    details = json.loads(details_json(chunk, "provider-1"))

    assert len(details) == len(chunk.visits)
    assert [detail["service_date"] for detail in details] == [v.service_date.isoformat() for v in chunk.visits]
    assert {detail["provider_id"] for detail in details} == {"provider-1"}
    assert not any(detail["upload_anyway"] for detail in details)


def test_the_file_name_and_page_carry_the_planned_visit() -> None:
    visit = visit_plan(10_000, service_days(TODAY, 4))[1234]
    date_part, patient_part, code_part, marker_part = file_name(visit).removesuffix(".pdf").split(" - ")
    text = " ".join(" ".join(read_page_texts(note_pdf(note_text(visit, PROVIDER)))).split())

    assert date.fromisoformat(date_part) == visit.service_date
    assert patient_part == f"{visit.last} {visit.first}".upper()
    assert code_part == visit.billed.split(",")[0]
    assert marker_part == MARKER
    assert f"Patient: {visit.patient}" in text
    assert f"DOB: {visit.birth_date:%m/%d/%Y}" in text
    assert MARKER in text


def test_each_note_is_its_own_file() -> None:
    visits = visit_plan(300, service_days(TODAY, 4))

    assert len({note_pdf(note_text(visit, PROVIDER)) for visit in visits}) == len(visits)
