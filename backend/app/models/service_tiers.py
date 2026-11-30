from __future__ import annotations

from sqlalchemy import text

__all__ = ["CHART_RATE_RANGE", "MAX_CHART_RATE_CENTS", "NEW_PRACTICE_TIER", "NEW_TIER_SQL", "SERVICE_TIERS"]

SERVICE_TIERS = ("coding", "queries", "complete")
NEW_PRACTICE_TIER = "complete"
NEW_TIER_SQL = text(f"'{NEW_PRACTICE_TIER}'")
MAX_CHART_RATE_CENTS = 10_000
CHART_RATE_RANGE = f"chart_rate_cents IS NULL OR chart_rate_cents BETWEEN 0 AND {MAX_CHART_RATE_CENTS}"
