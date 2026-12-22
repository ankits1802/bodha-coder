from __future__ import annotations

__all__ = ["CPT_PLANS", "MEDICARE_PLANS"]

MEDICARE_PLANS = frozenset({"medicare", "medicare_advantage"})
CPT_PLANS = frozenset({"commercial", "medicaid"})
