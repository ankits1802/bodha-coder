from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Literal

from sqlalchemy import ColumnElement, Date, DateTime, and_, cast, func, literal_column

from app.core.calendar import monday_bounds, month_bounds, month_of
from app.core.errors import Invalid

__all__ = [
    "FOLDER_ID_LENGTH",
    "FOLDER_KINDS",
    "MONTH",
    "WEEK",
    "DayRange",
    "FolderKind",
    "folder_key",
    "folder_range",
    "folder_view",
    "in_days",
]

MONTH, WEEK = "month", "week"
FOLDER_KINDS = (MONTH, WEEK)
FolderKind = Literal["month", "week"]
DayRange = tuple[date, date]
MONTH_ID_LENGTH = len("YYYY-MM")
WEEK_ID_LENGTH = len("YYYY-MM-DD")
FOLDER_ID_LENGTH = 32
ONE_DAY = timedelta(days=1)
TRUNCATE_TO = {MONTH: literal_column("'month'"), WEEK: literal_column("'week'")}


def folder_range(folder: str) -> DayRange:
    if len(folder) == MONTH_ID_LENGTH:
        return month_bounds(folder)
    if len(folder) == WEEK_ID_LENGTH:
        return monday_bounds(folder)
    raise Invalid(f"{folder} is not a folder; give a month (YYYY-MM) or the Monday that starts a week (YYYY-MM-DD)")


def folder_key(column: Any, by: FolderKind) -> ColumnElement[date]:
    return cast(func.date_trunc(TRUNCATE_TO[by], cast(column, DateTime)), Date)


def folder_view(start: date, by: FolderKind) -> dict[str, str]:
    folder = month_of(start) if by == MONTH else start.isoformat()
    _, after = folder_range(folder)
    return {"id": folder, "start": start.isoformat(), "end": (after - ONE_DAY).isoformat()}


def in_days(column: Any, days: DayRange) -> ColumnElement[bool]:
    start, after = days
    return and_(column >= start, column < after)
