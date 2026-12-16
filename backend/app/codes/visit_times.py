from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from types import MappingProxyType

__all__ = ["CPT_2023_MINUTES", "CPT_2024_TIMES_FROM", "cpt_2023_times", "minutes_on"]

CPT_2024_TIMES_FROM = date(2024, 1, 1)
CPT_2023_MINUTES: Mapping[str, str] = MappingProxyType({"99306": "45", "99307": "10-14", "99308": "15-29"})


def cpt_2023_times(service_date: date | None) -> bool:
    return service_date is not None and service_date < CPT_2024_TIMES_FROM


def minutes_on(code: str, minutes: str, service_date: date | None) -> str:
    return CPT_2023_MINUTES.get(code, minutes) if cpt_2023_times(service_date) else minutes
