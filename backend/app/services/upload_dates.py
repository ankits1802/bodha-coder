from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.codes.service_dates import service_date_gap
from app.core.calendar import day_bounds
from app.core.config import get_settings

__all__ = ["due_at", "service_date_problem"]


def service_date_problem(service_date: date, today: date) -> str | None:
    if service_date > today:
        return f"the date of service {service_date.isoformat()} is in the future"
    return service_date_gap(service_date)


def due_at(service_date: date, zone: ZoneInfo) -> datetime:
    _, day_after = day_bounds(service_date, zone)
    return day_after + timedelta(hours=get_settings().turnaround_hours)
