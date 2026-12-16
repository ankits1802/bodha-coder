from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest

from app.core.calendar import (
    calendar_day,
    day_bounds,
    day_range,
    monday_bounds,
    monday_of,
    month_bounds,
    month_of,
    quarter_bounds,
    quarter_of,
    short_day,
    week_bounds,
    zone_named,
)
from app.core.errors import Invalid

CHICAGO = ZoneInfo("America/Chicago")


def test_a_day_is_written_as_the_app_writes_it_with_a_three_letter_month():
    assert (calendar_day(date(2026, 9, 4)), calendar_day(date(2026, 12, 13))) == ("4 Sep 2026", "13 Dec 2026")


def test_a_short_day_drops_the_year_for_a_batch_name():
    assert (short_day(date(2026, 9, 4)), short_day(date(2026, 12, 14))) == ("4 Sep", "14 Dec")


def test_a_central_standard_time_day_runs_from_six_to_six_utc():
    assert day_bounds(date(2026, 11, 25), CHICAGO) == (
        datetime(2026, 11, 25, 6, tzinfo=UTC),
        datetime(2026, 11, 26, 6, tzinfo=UTC),
    )


def test_the_day_daylight_saving_ends_lasts_twenty_five_hours():
    start, end = day_bounds(date(2026, 11, 1), CHICAGO)
    assert (start, end) == (datetime(2026, 11, 1, 5, tzinfo=UTC), datetime(2026, 11, 2, 6, tzinfo=UTC))
    assert (end - start).total_seconds() == 25 * 3600


def test_a_week_runs_from_monday_midnight_to_the_next_monday_in_the_practices_zone():
    sunday_evening_in_chicago = datetime(2026, 12, 7, 3, tzinfo=UTC)
    assert week_bounds(sunday_evening_in_chicago, CHICAGO) == (
        datetime(2026, 11, 30, 6, tzinfo=UTC),
        datetime(2026, 12, 7, 6, tzinfo=UTC),
    )
    monday_morning_in_chicago = datetime(2026, 12, 7, 6, tzinfo=UTC)
    assert week_bounds(monday_morning_in_chicago, CHICAGO)[0] == datetime(2026, 12, 7, 6, tzinfo=UTC)


def test_the_week_daylight_saving_ends_in_lasts_one_hour_more():
    start, end = week_bounds(datetime(2026, 11, 1, 12, tzinfo=UTC), CHICAGO)
    assert (start, end) == (datetime(2026, 10, 26, 5, tzinfo=UTC), datetime(2026, 11, 2, 6, tzinfo=UTC))
    assert (end - start).total_seconds() == (7 * 24 + 1) * 3600


@pytest.mark.parametrize("name", ["", "Mars/Olympus_Mons", "../etc/passwd", "x" * 65])
def test_names_that_are_not_time_zones_are_refused(name):
    with pytest.raises(Invalid):
        zone_named(name)


def test_a_month_runs_from_its_first_day_to_the_first_day_of_the_next():
    assert month_bounds("2026-11") == (date(2026, 11, 1), date(2026, 12, 1))
    assert month_bounds("2028-02") == (date(2028, 2, 1), date(2028, 3, 1))


def test_december_ends_on_the_first_of_january():
    assert month_bounds("2026-12") == (date(2026, 12, 1), date(2027, 1, 1))


def test_the_month_of_a_day_is_written_year_dash_month():
    assert month_of(date(2026, 3, 31)) == "2026-03"


NOT_MONTHS = ["2026-13", "2026-00", "0000-05", "2026-1", "November", "2026-11-01", "", " 2026-11", "+2026-11"]


@pytest.mark.parametrize("month", NOT_MONTHS)
def test_text_that_is_not_a_month_is_refused(month):
    with pytest.raises(Invalid):
        month_bounds(month)


def test_the_monday_of_a_day_is_the_monday_on_or_before_it():
    assert monday_of(date(2026, 11, 22)) == date(2026, 11, 16)
    assert monday_of(date(2026, 11, 23)) == date(2026, 11, 23)
    assert monday_of(date(2026, 1, 1)) == date(2025, 12, 29)


def test_a_week_runs_from_its_monday_to_the_next_monday_across_a_month_and_a_year():
    assert monday_bounds("2026-11-16") == (date(2026, 11, 16), date(2026, 11, 23))
    assert monday_bounds("2026-11-30") == (date(2026, 11, 30), date(2026, 12, 7))
    assert monday_bounds("2025-12-29") == (date(2025, 12, 29), date(2026, 1, 5))


@pytest.mark.parametrize(
    "week", ["2026-11-17", "2026-11-22", "2026-11-31", "2026-11-1", "20261116", "2026-W47-1", "", "9999-12-27"]
)
def test_anything_but_a_monday_written_year_month_day_is_refused(week):
    with pytest.raises(Invalid):
        monday_bounds(week)


def test_the_last_month_and_quarter_the_calendar_can_end_are_the_last_counted():
    assert month_bounds("9999-11") == (date(9999, 11, 1), date(9999, 12, 1))
    assert quarter_bounds("9999-Q3") == (date(9999, 7, 1), date(9999, 10, 1))
    with pytest.raises(Invalid):
        month_bounds("9999-12")
    with pytest.raises(Invalid):
        quarter_bounds("9999-Q4")


def test_a_range_without_dates_ends_today_and_spans_the_default_days():
    assert day_range(None, None, date(2026, 12, 6), default_days=90, max_days=366) == (
        date(2026, 9, 8),
        date(2026, 12, 6),
    )


def test_a_range_with_only_an_end_counts_back_from_that_end():
    assert day_range(None, date(2026, 3, 1), date(2026, 12, 6), default_days=30, max_days=92) == (
        date(2026, 1, 31),
        date(2026, 3, 1),
    )


def test_a_range_of_exactly_the_most_days_is_kept():
    assert day_range(date(2026, 1, 1), date(2026, 4, 2), date(2026, 12, 6), default_days=30, max_days=92) == (
        date(2026, 1, 1),
        date(2026, 4, 2),
    )


@pytest.mark.parametrize(
    ("start", "end"),
    [(date(2026, 5, 2), date(2026, 5, 1)), (date(2026, 1, 1), date(2026, 4, 3))],
)
def test_a_range_backwards_or_longer_than_the_most_days_is_refused(start, end):
    with pytest.raises(Invalid):
        day_range(start, end, date(2026, 12, 6), default_days=30, max_days=92)


@pytest.mark.parametrize(
    ("day", "quarter"),
    [
        (date(2026, 1, 1), "2026-Q1"),
        (date(2026, 3, 31), "2026-Q1"),
        (date(2026, 4, 1), "2026-Q2"),
        (date(2025, 12, 31), "2025-Q4"),
    ],
)
def test_the_quarter_of_a_day_is_written_year_dash_q_and_its_number(day, quarter):
    assert quarter_of(day) == quarter


def test_a_quarter_runs_from_its_first_day_to_the_first_day_of_the_next():
    assert quarter_bounds("2026-Q1") == (date(2026, 1, 1), date(2026, 4, 1))
    assert quarter_bounds("2026-Q3") == (date(2026, 7, 1), date(2026, 10, 1))
    assert quarter_bounds("2026-Q4") == (date(2026, 10, 1), date(2027, 1, 1))


@pytest.mark.parametrize("text", ["2026-Q5", "2026-Q0", "2026-4", "Q4-2026", "0000-Q1", ""])
def test_anything_but_a_quarter_is_refused(text):
    with pytest.raises(Invalid):
        quarter_bounds(text)
