from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from types import MappingProxyType

from app.codes.visit_times import cpt_2023_times

__all__ = [
    "COGNITIVE_ASSESSMENT",
    "CPT_2023_FIRST_UNIT_MINUTES",
    "CPT_PROLONGED",
    "FACILITY_PROLONGED",
    "FIRST_UNIT_MINUTES",
    "MEDICARE_HOME_PROLONGED",
    "MEDICARE_INPATIENT_PROLONGED",
    "MEDICARE_NURSING_PROLONGED",
    "MEDICARE_OFFICE_PROLONGED",
    "MEDICARE_PROLONGED",
    "OFFICE_PROLONGED",
    "OUTSIDE_FEE_SCHEDULE",
    "PROLONGED_CODES",
    "PROLONGED_STEP_MINUTES",
    "VisitTime",
    "first_unit_minutes",
    "prolonged_code_for",
    "prolonged_problem",
    "prolonged_units",
    "prolonged_units_due",
]

OFFICE_PROLONGED = "99417"
FACILITY_PROLONGED = "99418"
MEDICARE_OFFICE_PROLONGED = "G2212"
MEDICARE_INPATIENT_PROLONGED = "G0316"
MEDICARE_NURSING_PROLONGED = "G0317"
MEDICARE_HOME_PROLONGED = "G0318"
COGNITIVE_ASSESSMENT = "99483"
PROLONGED_STEP_MINUTES = 15
FIRST_UNIT_MINUTES: Mapping[str, Mapping[str, int]] = MappingProxyType(
    {
        OFFICE_PROLONGED: MappingProxyType(
            {"99205": 75, "99215": 55, "99245": 70, "99345": 90, "99350": 75, "99483": 75}
        ),
        FACILITY_PROLONGED: MappingProxyType(
            {"99223": 90, "99233": 65, "99236": 100, "99255": 95, "99306": 65, "99310": 60}
        ),
        MEDICARE_OFFICE_PROLONGED: MappingProxyType({"99205": 89, "99215": 69, "99483": 100}),
        MEDICARE_INPATIENT_PROLONGED: MappingProxyType({"99223": 90, "99233": 65, "99236": 110}),
        MEDICARE_NURSING_PROLONGED: MappingProxyType({"99306": 95, "99310": 85}),
        MEDICARE_HOME_PROLONGED: MappingProxyType({"99345": 140, "99350": 110}),
    }
)
CPT_2023_FIRST_UNIT_MINUTES: Mapping[str, Mapping[str, int]] = MappingProxyType(
    {FACILITY_PROLONGED: MappingProxyType({"99306": 60})}
)
PROLONGED_CODES = frozenset(FIRST_UNIT_MINUTES)
CPT_PROLONGED = frozenset({OFFICE_PROLONGED, FACILITY_PROLONGED})
MEDICARE_PROLONGED = PROLONGED_CODES - CPT_PROLONGED
OUTSIDE_FEE_SCHEDULE = CPT_PROLONGED


@dataclass(frozen=True, slots=True)
class VisitTime:
    code: str | None
    by_time: bool
    minutes: int | None
    service_date: date | None = None
    billed: str | None = None
    waits: bool = False
    changes: bool = False


def prolonged_code_for(visit: str | None, *, medicare: bool) -> str | None:
    codes = MEDICARE_PROLONGED if medicare else CPT_PROLONGED
    return next((code for code in sorted(codes) if (visit or "") in FIRST_UNIT_MINUTES[code]), None)


def first_unit_minutes(add_on: str, visit: str | None, *, service_date: date | None = None) -> int | None:
    earlier = CPT_2023_FIRST_UNIT_MINUTES.get(add_on, {}).get(visit or "") if cpt_2023_times(service_date) else None
    return earlier if earlier is not None else FIRST_UNIT_MINUTES.get(add_on, {}).get(visit or "")


def prolonged_units(add_on: str, visit: str | None, minutes: int | None, *, service_date: date | None = None) -> int:
    start = first_unit_minutes(add_on, visit, service_date=service_date)
    if start is None or minutes is None or minutes < start:
        return 0
    return (minutes - start) // PROLONGED_STEP_MINUTES + 1


def prolonged_units_due(add_on: str, visit: VisitTime) -> int:
    return prolonged_units(add_on, visit.code, visit.minutes, service_date=visit.service_date) if visit.by_time else 0


def prolonged_problem(add_on: str, units: int, visit: VisitTime) -> str | None:
    starts = FIRST_UNIT_MINUTES.get(add_on)
    if starts is None:
        raise ValueError(f"{add_on} is not a prolonged service code")
    if visit.code not in starts:
        return f"{add_on} is reported only with {_either(tuple(starts))}, not with {visit.code or 'no visit code'}."
    if not visit.by_time or visit.minutes is None:
        return f"{add_on} needs a visit level chosen by documented total time, not by medical decision making."
    due = prolonged_units(add_on, visit.code, visit.minutes, service_date=visit.service_date)
    if due == 0:
        start = first_unit_minutes(add_on, visit.code, service_date=visit.service_date)
        return f"{visit.minutes} minutes is short of the {start} minutes {add_on} needs with {visit.code}."
    if units != due:
        return f"{visit.minutes} minutes with {visit.code} is {_units(due)} of {add_on}, not {units}."
    return None


def _either(codes: tuple[str, ...]) -> str:
    return codes[0] if len(codes) == 1 else f"{', '.join(codes[:-1])} or {codes[-1]}"


def _units(count: int) -> str:
    return f"{count} unit" if count == 1 else f"{count} units"
