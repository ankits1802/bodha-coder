from __future__ import annotations

from app.codes.payer_plans import CPT_PLANS, MEDICARE_PLANS

__all__ = ["FIRST_CRITICAL_CARE", "MORE_CRITICAL_CARE", "critical_care_units"]

FIRST_CRITICAL_CARE = "99291"
MORE_CRITICAL_CARE = "99292"
CPT_FIRST_UNIT_MINUTES = 75
MEDICARE_FIRST_UNIT_MINUTES = 104
UNIT_MINUTES = 30


def critical_care_units(minutes: int, payer_plan: str | None) -> frozenset[int]:
    starts = [
        start
        for start, plans in ((CPT_FIRST_UNIT_MINUTES, CPT_PLANS), (MEDICARE_FIRST_UNIT_MINUTES, MEDICARE_PLANS))
        if payer_plan is None or payer_plan in plans
    ]
    return frozenset(_units(minutes, start) for start in starts)


def _units(minutes: int, start: int) -> int:
    return 0 if minutes < start else (minutes - start) // UNIT_MINUTES + 1
