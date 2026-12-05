from datetime import date

import pytest

from app.codes.billing_codes import Code
from app.core.errors import Invalid
from app.models import Practice
from app.services.repeat_visit_settings import (
    DEFAULT_REPEAT_SETTINGS,
    RepeatSettings,
    RepeatWindow,
    checked_settings,
    days_text,
    is_skipped,
    repeat_settings,
)
from app.services.repeat_visits import (
    PlanPassage,
    RepeatSignal,
    Visit,
    WindowCount,
    primary_diagnosis,
    repeat_signal,
    same_plan,
)

WEEK, MONTH, QUARTER = RepeatWindow(days=7, visits=3), RepeatWindow(days=30, visits=6), RepeatWindow(days=90, visits=10)
DEFAULTS = (WEEK, MONTH, QUARTER)
TODAY = Visit(9, date(2026, 11, 6), "R42")


def test_the_primary_diagnosis_is_the_first_billed_icd_10_code():
    billed = [Code("99213", "CPT"), Code("R42", "ICD-10"), Code("I10", "ICD-10")]

    assert primary_diagnosis(billed) == "R42"
    assert primary_diagnosis([Code("E11.9", "ICD-10")]) == "E11.9"
    assert primary_diagnosis([Code("99213", "CPT")]) is None


def test_three_visits_in_a_week_for_the_same_problem_reach_the_week_window():
    earlier = [
        Visit(1, date(2026, 11, 2), "R42"),
        Visit(4, date(2026, 11, 4), "R42"),
        Visit(5, date(2026, 11, 5), "I10"),
    ]

    found = repeat_signal(TODAY, earlier, DEFAULTS)

    assert found == RepeatSignal(
        "R42",
        (WindowCount(WEEK, 3), WindowCount(MONTH, 3), WindowCount(QUARTER, 3)),
        WindowCount(WEEK, 3),
        (date(2026, 11, 2), date(2026, 11, 4), date(2026, 11, 6)),
        Visit(4, date(2026, 11, 4), "R42"),
    )


def test_two_visits_with_the_same_problem_reach_no_window():
    assert (
        repeat_signal(TODAY, [Visit(4, date(2026, 11, 4), "R42"), Visit(5, date(2026, 11, 5), "I10")], DEFAULTS) is None
    )


def test_a_window_of_seven_days_holds_the_visit_day_and_the_six_days_before_it():
    pair = (RepeatWindow(days=7, visits=2),)
    visit = Visit(9, date(2026, 11, 8), "R42")

    assert repeat_signal(visit, [Visit(1, date(2026, 11, 1), "R42")], pair) is None
    reached = repeat_signal(visit, [Visit(2, date(2026, 11, 2), "R42")], pair)
    assert reached is not None and reached.dates == (date(2026, 11, 2), date(2026, 11, 8))


def test_a_monthly_visitor_reaches_only_the_month_window():
    days = [date(2026, 10, 8), date(2026, 10, 13), date(2026, 10, 18), date(2026, 10, 23), date(2026, 10, 28)]
    earlier = [Visit(index, day, "M54.50") for index, day in enumerate(days, start=1)]
    visit = Visit(6, date(2026, 11, 2), "M54.50")

    found = repeat_signal(visit, earlier, DEFAULTS)

    assert found is not None
    assert (found.reported, found.counts[0], found.previous) == (
        WindowCount(MONTH, 6),
        WindowCount(WEEK, 2),
        earlier[-1],
    )


def test_visits_after_the_note_and_a_visit_without_a_diagnosis_do_not_count():
    later = [Visit(1, date(2026, 11, 2), "R42"), Visit(2, date(2026, 11, 7), "R42"), Visit(3, date(2026, 11, 8), "R42")]

    assert repeat_signal(TODAY, later, DEFAULTS) is None
    assert repeat_signal(Visit(9, date(2026, 11, 6), None), later, DEFAULTS) is None


PLAN = PlanPassage(0, 120, 11, 0b1111_0000)
OTHER = PlanPassage(130, 260, 22, 0b0000_1111_0000_1111 << 32)


def test_a_plan_is_unchanged_when_every_passage_has_its_copy_in_the_other_visit():
    near = PlanPassage(5, 125, 99, 0b1000_0000)
    far = PlanPassage(5, 125, 99, 0b0000_0000)

    assert same_plan([PLAN, OTHER], [OTHER, PLAN]) is True
    assert same_plan([near], [PLAN]) is True
    assert same_plan([far], [PLAN]) is False


def test_a_passage_added_or_dropped_changes_the_plan():
    assert same_plan([PLAN, OTHER], [PLAN]) is False
    assert same_plan([PLAN], [PLAN, OTHER]) is False
    assert same_plan([], [PLAN]) is False
    assert same_plan([PLAN], []) is False


def test_settings_keep_the_windows_by_days_and_refuse_what_cannot_be_checked():
    saved = checked_settings([QUARTER, WEEK], [" Cardiology "])

    assert saved == RepeatSettings((WEEK, QUARTER), ("Cardiology",))
    for windows, specialties, message in (
        ([WEEK, RepeatWindow(days=7, visits=4)], [], "each window needs its own number of days"),
        ([RepeatWindow(days=day, visits=3) for day in range(1, 7)], [], "check at most 5 windows"),
        ([RepeatWindow(days=366, visits=3)], [], "a window is 1 to 365 days"),
        ([RepeatWindow(days=0, visits=3)], [], "a window is 1 to 365 days"),
        ([RepeatWindow(days=7, visits=1)], [], "a window counts 2 to 50 visits"),
        ([RepeatWindow(days=7, visits=51)], [], "a window counts 2 to 50 visits"),
        ([WEEK], ["Cardiology", "cardiology"], "each specialty is listed once"),
        ([WEEK], ["  "], "a specialty is 1 to 80 characters"),
    ):
        with pytest.raises(Invalid) as refused:
            checked_settings(windows, specialties)
        assert refused.value.message == message


def test_a_window_of_one_day_reads_in_the_singular():
    assert (days_text(1), days_text(7)) == ("1 day", "7 days")


def test_a_listed_specialty_is_matched_in_any_case():
    settings = RepeatSettings(DEFAULTS, ("Cardiology",))

    assert is_skipped(settings, "  cardiology ") is True
    assert is_skipped(settings, "Internal medicine") is False
    assert is_skipped(settings, None) is False


def test_a_practice_without_a_stored_value_checks_the_three_default_windows():
    stored = {"version": 1, "windows": [{"visits": 4, "days": 14}], "skip_specialties": ["Nephrology"]}

    assert repeat_settings(Practice(id="p1", setup={})) == DEFAULT_REPEAT_SETTINGS == RepeatSettings(DEFAULTS, ())
    assert repeat_settings(Practice(id="p1", setup={"repeat_visits": stored})) == RepeatSettings(
        (RepeatWindow(days=14, visits=4),), ("Nephrology",)
    )
    with pytest.raises(ValueError, match="unknown version"):
        repeat_settings(Practice(id="p1", setup={"repeat_visits": {**stored, "version": 2}}))
