from __future__ import annotations

import re
from datetime import MAXYEAR, UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.core.errors import Invalid

MAX_ZONE_NAME = 64
MONTHS_PER_YEAR = 12
DAYS_PER_WEEK = 7
QUARTER_PATTERN = re.compile(r"(\d{4})-Q([1-4])")
MONTHS_PER_QUARTER = 3
QUARTERS_PER_YEAR = MONTHS_PER_YEAR // MONTHS_PER_QUARTER


def zone_named(name: str) -> ZoneInfo:
    if not name or len(name) > MAX_ZONE_NAME:
        raise Invalid("choose a time zone")
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise Invalid(f"{name} is not a time zone") from error


def day_bounds(day: date, zone: ZoneInfo) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time.min, zone)
    end = datetime.combine(day + timedelta(days=1), time.min, zone)
    return start.astimezone(UTC), end.astimezone(UTC)


def today_in(zone: ZoneInfo) -> date:
    return datetime.now(zone).date()


def week_bounds(moment: datetime, zone: ZoneInfo) -> tuple[datetime, datetime]:
    monday = monday_of(moment.astimezone(zone).date())
    return day_bounds(monday, zone)[0], day_bounds(monday + timedelta(days=DAYS_PER_WEEK), zone)[0]


def monday_of(day: date) -> date:
    return day - timedelta(days=day.weekday())


def monday_bounds(week: str) -> tuple[date, date]:
    try:
        monday = date.fromisoformat(week)
    except ValueError as error:
        raise Invalid(f"{week} is not a day (YYYY-MM-DD)") from error
    if monday.isoformat() != week:
        raise Invalid(f"{week} is not a day (YYYY-MM-DD)")
    if monday != monday_of(monday):
        raise Invalid(f"{week} is a {monday:%A}; a week starts on its Monday")
    if monday > date.max - timedelta(days=DAYS_PER_WEEK):
        raise Invalid(f"{week} ends past the last day the calendar holds")
    return monday, monday + timedelta(days=DAYS_PER_WEEK)


def shift_years(day: date, years: int) -> date:
    try:
        return day.replace(year=day.year + years)
    except ValueError:
        return day.replace(year=day.year + years, day=28)


def day_range(
    start: date | None, end: date | None, today: date, *, default_days: int, max_days: int
) -> tuple[date, date]:
    last = end or today
    first = start or last - timedelta(days=default_days - 1)
    if first > last:
        raise Invalid("the start date is after the end date")
    if (last - first).days + 1 > max_days:
        raise Invalid(f"choose at most {max_days} days")
    return first, last


def calendar_day(day: date) -> str:
    return f"{day.day} {day:%b %Y}"


def short_day(day: date) -> str:
    return f"{day.day} {day:%b}"


def month_of(day: date) -> str:
    return f"{day.year:04d}-{day.month:02d}"


def month_start(month: str) -> date:
    year, _, number = month.partition("-")
    try:
        first = date(int(year), int(number), 1)
    except (ValueError, OverflowError) as error:
        raise Invalid(f"{month} is not a month (YYYY-MM)") from error
    if month_of(first) != month:
        raise Invalid(f"{month} is not a month (YYYY-MM)")
    return first


def month_bounds(month: str) -> tuple[date, date]:
    first = month_start(month)
    if first.year == MAXYEAR and first.month == MONTHS_PER_YEAR:
        raise Invalid(f"{month} ends past the last day the calendar holds")
    after = date(first.year + 1, 1, 1) if first.month == MONTHS_PER_YEAR else date(first.year, first.month + 1, 1)
    return first, after


def quarter_of(day: date) -> str:
    return f"{day.year:04d}-Q{(day.month - 1) // MONTHS_PER_QUARTER + 1}"


def quarter_bounds(quarter: str) -> tuple[date, date]:
    found = QUARTER_PATTERN.fullmatch(quarter)
    if found is None or int(found.group(1)) < 1:
        raise Invalid(f"{quarter} is not a quarter (YYYY-Qn)")
    year, number = int(found.group(1)), int(found.group(2))
    if year == MAXYEAR and number == QUARTERS_PER_YEAR:
        raise Invalid(f"{quarter} ends past the last day the calendar holds")
    first = date(year, (number - 1) * MONTHS_PER_QUARTER + 1, 1)
    after = date(year + 1, 1, 1) if number == QUARTERS_PER_YEAR else date(year, number * MONTHS_PER_QUARTER + 1, 1)
    return first, after
