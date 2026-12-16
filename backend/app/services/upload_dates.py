from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.core.calendar import day_bounds
from app.core.config import get_settings

__all__ = ["due_at"]


def due_at(service_date: date, zone: ZoneInfo) -> datetime:
    _, day_after = day_bounds(service_date, zone)
    return day_after + timedelta(hours=get_settings().turnaround_hours)
