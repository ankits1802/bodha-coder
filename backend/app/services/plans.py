from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from types import MappingProxyType

from app.core.calendar import calendar_day
from app.core.errors import Invalid
from app.core.plurals import counted

__all__ = [
    "CATALOG",
    "ENTERPRISE",
    "PER_CHART",
    "PLAN_KEYS",
    "NO_END_DATE",
    "PRICINGS",
    "TRIAL",
    "PlanTerms",
    "plan_terms",
    "plan_with_seats",
    "renewal_words",
]

TRIAL = "trial"
PER_CHART = "per_chart"
ENTERPRISE = "enterprise"
NO_END_DATE = "no end date"
PRICINGS = ("free", "per_chart", "custom")
FREE, PER_CHART_PRICING, CUSTOM = PRICINGS


@dataclass(frozen=True)
class PlanTerms:
    key: str
    name: str
    pricing: str
    max_users: int | None
    max_providers: int | None


CATALOG: Mapping[str, PlanTerms] = MappingProxyType(
    {
        TRIAL: PlanTerms(TRIAL, "Trial", FREE, max_users=5, max_providers=2),
        PER_CHART: PlanTerms(PER_CHART, "Per chart", PER_CHART_PRICING, max_users=None, max_providers=None),
        ENTERPRISE: PlanTerms(ENTERPRISE, "Enterprise", CUSTOM, max_users=None, max_providers=None),
    }
)
PLAN_KEYS = tuple(CATALOG)


def plan_terms(key: str) -> PlanTerms:
    terms = CATALOG.get(key)
    if terms is None:
        raise Invalid(f"unknown plan {key}")
    return terms


def plan_with_seats(key: str, seats: int) -> str:
    return f"{plan_terms(key).name}, {counted(seats, 'seat')}"


def renewal_words(key: str, until: date | None) -> str:
    ends = f"renews {calendar_day(until)}" if until else NO_END_DATE
    return f"{plan_terms(key).name}, {ends}"
