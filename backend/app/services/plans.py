from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from app.core.errors import Invalid

__all__ = [
    "CATALOG",
    "ENTERPRISE",
    "PER_CHART",
    "PLAN_KEYS",
    "PRICINGS",
    "TRIAL",
    "PlanTerms",
    "plan_terms",
]

TRIAL = "trial"
PER_CHART = "per_chart"
ENTERPRISE = "enterprise"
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
