from datetime import date, datetime

import pytest

from app.services.same_visits import SameVisit, Visit
from app.services.visit_patterns import (
    SHARE_FAMILY_CODES,
    CodeShare,
    PatientVisit,
    ShareCount,
    month_shares,
    patient_count,
    patients_seen_often,
    provider_shares,
    share_of,
    standing_of,
)

ORTIZ, PARK = "provider-ortiz", "provider-park"
BORN = date(1950, 2, 3)


def _visits(
    provider: str, name: str, days: list[int], *, month: int = 10, born: date | None = None
) -> list[PatientVisit]:
    return [
        PatientVisit(f"{provider}-{name}-{month}-{day}", provider, date(2025, month, day), name, born) for day in days
    ]


def test_six_visits_in_one_calendar_month_by_one_provider_flag_the_patient_whatever_the_name_order():
    visits = _visits(ORTIZ, "REYES MARISOL", [1, 3, 5]) + _visits(ORTIZ, "Marisol Reyes", [7, 9, 11])

    [found] = patients_seen_often(visits)

    assert (found.provider_id, found.month, len(found.visits)) == (ORTIZ, "2025-10", 6)
    assert [visit.service_date.day for visit in found.visits] == [1, 3, 5, 7, 9, 11]


def test_five_visits_or_six_split_across_months_providers_or_birth_dates_are_not_flagged():
    five = _visits(ORTIZ, "Jonah Pike", [1, 2, 3, 4, 5])
    months = _visits(ORTIZ, "Oda Vale", [27, 28, 29, 30]) + _visits(ORTIZ, "Oda Vale", [1, 2], month=11)
    providers = _visits(ORTIZ, "Hugo Tanaka", [1, 2, 3]) + _visits(PARK, "Hugo Tanaka", [4, 5, 6])
    births = _visits(ORTIZ, "Ada Okafor", [1, 2, 3], born=BORN) + _visits(
        ORTIZ, "Ada Okafor", [4, 5, 6], born=date(1990, 1, 1)
    )

    assert patients_seen_often(five + months + providers + births) == []


def test_patients_seen_often_count_once_across_months_and_apart_when_their_birth_dates_differ():
    october = _visits(ORTIZ, "Marisol Reyes", [1, 2, 3, 4, 5, 6], born=BORN)
    november = _visits(ORTIZ, "REYES Marisol", [3, 4, 5, 6, 7, 8], month=11, born=BORN)
    first_ada = _visits(ORTIZ, "Ada Okafor", [1, 2, 3, 4, 5, 6], born=BORN)
    second_ada = _visits(ORTIZ, "Ada Okafor", [11, 12, 13, 14, 15, 16], born=date(1990, 1, 1))
    elsewhere = _visits(PARK, "Marisol Reyes", [1, 2, 3, 4, 5, 6], born=BORN)

    seen = patients_seen_often(october + november + first_ada + second_ada + elsewhere)

    assert (len(seen), patient_count(seen)) == (5, 4)
    assert patient_count([]) == 0


def test_a_visit_without_a_birth_date_never_joins_two_patients_of_the_same_name_together():
    undated = _visits(ORTIZ, "Ada Okafor", [1])
    first = _visits(ORTIZ, "Ada Okafor", [2, 3, 4], born=BORN)
    second = _visits(ORTIZ, "Ada Okafor", [5, 6, 7], born=date(1990, 1, 1))

    assert patients_seen_often(undated + first + second) == []


def test_a_visit_without_a_birth_date_joins_the_one_patient_of_that_name():
    undated = _visits(ORTIZ, "Ada Okafor", [1])
    dated = _visits(ORTIZ, "Ada Okafor", [2, 3, 4, 5, 6], born=BORN)

    [found] = patients_seen_often(undated + dated)

    assert [visit.service_date.day for visit in found.visits] == [1, 2, 3, 4, 5, 6]


def test_an_unnamed_visit_counts_for_no_one():
    assert patients_seen_often(_visits(ORTIZ, "", [1, 2, 3, 4, 5, 6])) == []


def test_the_most_seen_patient_comes_first():
    found = patients_seen_often(
        _visits(ORTIZ, "Freya Olsen", list(range(1, 7))) + _visits(PARK, "Lian Chen", list(range(1, 10)))
    )

    assert [(item.patient_name, len(item.visits)) for item in found] == [("Lian Chen", 9), ("Freya Olsen", 6)]


def test_the_shared_family_is_the_subsequent_nursing_facility_visits():
    assert SHARE_FAMILY_CODES == ("99307", "99308", "99309", "99310")


def _counts(provider: str, month: str, **codes: int) -> list[ShareCount]:
    return [ShareCount(provider, month, code.removeprefix("c"), visits) for code, visits in codes.items()]


def test_a_share_is_the_99310_visits_over_every_subsequent_nursing_facility_visit():
    counts = _counts(ORTIZ, "2026-10", c99310=61, c99309=30, c99308=9)

    assert share_of(counts) == CodeShare(visits=100, coded=61)
    assert share_of(counts).share == 0.61
    assert CodeShare(0, 0).share is None


@pytest.mark.parametrize(
    ("own", "practice", "standing"),
    [
        (CodeShare(100, 61), CodeShare(1000, 180), "far_above"),
        (CodeShare(100, 34), CodeShare(1000, 180), "above"),
        (CodeShare(100, 22), CodeShare(1000, 180), "in_range"),
        (CodeShare(100, 12), CodeShare(1000, 180), "in_range"),
        (CodeShare(9, 9), CodeShare(1000, 180), "few"),
        (CodeShare(100, 50), CodeShare(0, 0), "no_baseline"),
        (CodeShare(100, 50), CodeShare(9, 2), "no_baseline"),
        (CodeShare(100, 23), CodeShare(1000, 180), "in_range"),
        (CodeShare(1000, 231), CodeShare(1000, 180), "above"),
        (CodeShare(100, 36), CodeShare(1000, 180), "far_above"),
    ],
)
def test_a_provider_stands_against_the_practice_share(own, practice, standing):
    assert standing_of(own, practice) == standing


def test_providers_are_ranked_by_share_and_each_carries_its_months():
    counts = _counts(ORTIZ, "2026-10", c99310=6, c99309=4) + _counts(ORTIZ, "2026-11", c99310=2, c99309=8)
    counts += _counts(PARK, "2026-10", c99310=1, c99309=19)

    rows = provider_shares(counts, {ORTIZ: "Rena Ortiz", PARK: "Lee Park"})

    assert [(row["provider_name"], row["visits"], row["coded"], row["share"]) for row in rows] == [
        ("Rena Ortiz", 20, 8, 0.4),
        ("Lee Park", 20, 1, 0.05),
    ]
    assert rows[0]["months"] == month_shares(
        _counts(ORTIZ, "2026-10", c99310=6, c99309=4) + _counts(ORTIZ, "2026-11", c99310=2, c99309=8)
    )
    assert [month["share"] for month in rows[0]["months"]] == [0.6, 0.2]


def test_a_same_visit_is_matched_only_within_one_audit_or_within_regular_work():
    held = SameVisit(
        "n1", "p1", date(2026, 11, 25), "a.pdf", "ready", datetime(2026, 11, 26), "Marisol Reyes", None, "Marisol Reyes"
    )
    audited = SameVisit(
        "n2",
        "p1",
        date(2026, 11, 25),
        "b.pdf",
        "ready",
        datetime(2026, 11, 26),
        "Marisol Reyes",
        None,
        "Marisol Reyes",
        project_id="x",
    )

    assert not held.same_visit_as(audited) and not audited.same_visit_as(held)
    assert held.sees(Visit("p1", date(2026, 11, 25), "REYES MARISOL"))
    assert not held.sees(Visit("p1", date(2026, 11, 25), "REYES MARISOL", project_id="x"))
    assert audited.sees(Visit("p1", date(2026, 11, 25), "REYES MARISOL", project_id="x"))
