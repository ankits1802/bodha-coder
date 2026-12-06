from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

from sqlalchemy import text

__all__ = [
    "CHART_RATE_RANGE",
    "MAX_CHART_RATE_CENTS",
    "NEW_PRACTICE_TIER",
    "NEW_TIER_SQL",
    "PRACTICE_TIERS",
    "RETIRED_TIERS",
    "SERVICE_TIERS",
    "TIER_RATES_CENTS",
]

SERVICE_TIERS = ("coding", "queries", "complete")
RETIRED_TIERS = ("queries",)
PRACTICE_TIERS = tuple(tier for tier in SERVICE_TIERS if tier not in RETIRED_TIERS)
TIER_RATES_CENTS: Mapping[str, int] = MappingProxyType({"coding": 20, "complete": 50})
NEW_PRACTICE_TIER = "complete"
NEW_TIER_SQL = text(f"'{NEW_PRACTICE_TIER}'")
MAX_CHART_RATE_CENTS = 10_000
CHART_RATE_RANGE = f"chart_rate_cents IS NULL OR chart_rate_cents BETWEEN 0 AND {MAX_CHART_RATE_CENTS}"
