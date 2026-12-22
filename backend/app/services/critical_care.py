from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace

from app.codes.billing_codes import Code
from app.codes.critical_care import FIRST_CRITICAL_CARE, MORE_CRITICAL_CARE, critical_care_units
from app.codes.prolonged import VisitTime
from app.services.finding import Finding

__all__ = ["with_critical_care"]

TITLE = "Critical care time"
RULE = "{minutes} minutes of critical care is {due} of 99292, not {units}. {thresholds}"
THRESHOLDS = "CPT counts the first unit from 75 minutes and Medicare from 104."


def with_critical_care(
    findings: Iterable[Finding], billed: tuple[Code, ...], timing: VisitTime | None, payer_plan: str | None
) -> list[Finding]:
    line = _billed_line(billed, timing, payer_plan)
    checked = _checked_adds(findings, timing, payer_plan)
    return [*checked, line] if line is not None else checked


def _billed_line(billed: tuple[Code, ...], timing: VisitTime | None, payer_plan: str | None) -> Finding | None:
    units = sum(code.units for code in billed if code.code == MORE_CRITICAL_CARE)
    allowed = _allowed(timing, payer_plan)
    if not units or timing is None or allowed is None or units in allowed:
        return None
    due = max(allowed)
    key = f"cpt:{MORE_CRITICAL_CARE}"
    reason = _reason(timing, due, units)
    if due == 0:
        return Finding("code_review", key, "remove", TITLE, reason, MORE_CRITICAL_CARE)
    detail = {"units": due}
    return Finding("code_review", key, "replace", TITLE, reason, MORE_CRITICAL_CARE, MORE_CRITICAL_CARE, detail=detail)


def _checked_adds(findings: Iterable[Finding], timing: VisitTime | None, payer_plan: str | None) -> list[Finding]:
    allowed = _allowed(timing, payer_plan)
    if timing is None or allowed is None:
        return list(findings)
    return [checked for item in findings if (checked := _checked(item, timing, allowed)) is not None]


def _checked(item: Finding, timing: VisitTime, allowed: frozenset[int]) -> Finding | None:
    if item.action != "add" or item.code_after != MORE_CRITICAL_CARE:
        return item
    units, due = int(item.detail.get("units", 1)), max(allowed)
    if units in allowed:
        return item
    if due == 0:
        return None
    reasoning = " ".join(part for part in (item.reasoning, _reason(timing, due, units)) if part)
    return replace(item, reasoning=reasoning, detail={**item.detail, "units": due})


def _allowed(timing: VisitTime | None, payer_plan: str | None) -> frozenset[int] | None:
    if timing is None or timing.code != FIRST_CRITICAL_CARE or timing.minutes is None:
        return None
    return critical_care_units(timing.minutes, payer_plan)


def _reason(timing: VisitTime, due: int, units: int) -> str:
    return RULE.format(minutes=timing.minutes, due=_units(due), units=units, thresholds=THRESHOLDS)


def _units(count: int) -> str:
    return "no unit" if count == 0 else f"{count} unit{'s' if count > 1 else ''}"
