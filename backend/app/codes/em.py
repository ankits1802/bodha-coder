from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from types import MappingProxyType
from typing import Literal

from app.codes.visit_times import minutes_on

Direction = Literal["keep", "lower", "raise", "replace", "add", "not_applicable"]

MDM_LEVELS = ("Straightforward", "Low", "Moderate", "High")
LEVEL_ORDER = ("Minimal", *MDM_LEVELS)
VISIT_RULES_FROM = date(2023, 1, 1)
VISIT_RULES_GAP = "Visit levels before 1 Jan 2023 follow the older E/M rules"
FACILITY_PREFIXES = ("nursing", "inpatient")
ACCEPT_ONLY_LEVEL_CHANGES: frozenset[tuple[str, str]] = frozenset({("99310", "99309")})
_FIRST_NUMBER = re.compile(r"\d+")
_OVER = "over "
_OR_LESS = "or less"


@dataclass(frozen=True)
class EmLevel:
    code: str
    mdm: str
    minutes: str


@dataclass(frozen=True)
class EmFamily:
    id: str
    label: str
    levels: tuple[EmLevel, ...]
    add_ons: tuple[EmLevel, ...] = ()


def _family(family_id: str, label: str, *levels: tuple[str, str, str]) -> EmFamily:
    return EmFamily(family_id, label, tuple(EmLevel(*level) for level in levels))


def _timed_family(family_id: str, label: str, level: tuple[str, str], add_on: tuple[str, str]) -> EmFamily:
    return EmFamily(family_id, label, (EmLevel(level[0], "", level[1]),), (EmLevel(add_on[0], "", add_on[1]),))


EM_FAMILIES: tuple[EmFamily, ...] = (
    _family(
        "office_new",
        "Office visit, new patient",
        ("99202", "Straightforward", "15-29"),
        ("99203", "Low", "30-44"),
        ("99204", "Moderate", "45-59"),
        ("99205", "High", "60-74"),
    ),
    _family(
        "office_established",
        "Office visit, established patient",
        ("99211", "Minimal", ""),
        ("99212", "Straightforward", "10-19"),
        ("99213", "Low", "20-29"),
        ("99214", "Moderate", "30-39"),
        ("99215", "High", "40-54"),
    ),
    _family(
        "office_consult",
        "Office consultation",
        ("99242", "Straightforward", "20"),
        ("99243", "Low", "30"),
        ("99244", "Moderate", "40"),
        ("99245", "High", "55"),
    ),
    _family(
        "nursing_initial",
        "Nursing facility, initial",
        ("99304", "Low", "25"),
        ("99305", "Moderate", "35"),
        ("99306", "High", "50"),
    ),
    _family(
        "nursing_subsequent",
        "Nursing facility, subsequent",
        ("99307", "Straightforward", "10-19"),
        ("99308", "Low", "20-29"),
        ("99309", "Moderate", "30-44"),
        ("99310", "High", "45+"),
    ),
    _family("nursing_discharge", "Nursing facility discharge", ("99315", "", "30 or less"), ("99316", "", "over 30")),
    _family(
        "inpatient_initial",
        "Hospital inpatient or observation, initial",
        ("99221", "Low", "40"),
        ("99222", "Moderate", "55"),
        ("99223", "High", "75"),
    ),
    _family(
        "inpatient_subsequent",
        "Hospital inpatient or observation, subsequent",
        ("99231", "Low", "25"),
        ("99232", "Moderate", "35"),
        ("99233", "High", "50"),
    ),
    _family(
        "inpatient_same_day",
        "Hospital inpatient or observation, admitted and discharged the same date",
        ("99234", "Low", "45"),
        ("99235", "Moderate", "70"),
        ("99236", "High", "85"),
    ),
    _family("inpatient_discharge", "Hospital discharge", ("99238", "", "30 or less"), ("99239", "", "over 30")),
    _family(
        "inpatient_consult",
        "Inpatient consultation",
        ("99252", "Straightforward", "35"),
        ("99253", "Low", "45"),
        ("99254", "Moderate", "60"),
        ("99255", "High", "80"),
    ),
    _family(
        "emergency",
        "Emergency department visit",
        ("99281", "Minimal", ""),
        ("99282", "Straightforward", ""),
        ("99283", "Low", ""),
        ("99284", "Moderate", ""),
        ("99285", "High", ""),
    ),
    _timed_family(
        "critical_care",
        "Critical care",
        ("99291", "30-74"),
        ("99292", "each additional 30 beyond the first 74"),
    ),
    _family(
        "home_new",
        "Home or residence visit, new patient",
        ("99341", "Straightforward", "15"),
        ("99342", "Low", "30"),
        ("99344", "Moderate", "60"),
        ("99345", "High", "75"),
    ),
    _family(
        "home_established",
        "Home or residence visit, established patient",
        ("99347", "Straightforward", "20"),
        ("99348", "Low", "30"),
        ("99349", "Moderate", "40"),
        ("99350", "High", "60"),
    ),
)

_BY_CODE: dict[str, tuple[EmFamily, int]] = {
    level.code: (family, index) for family in EM_FAMILIES for index, level in enumerate(family.levels)
}
NEW_PATIENT = "New patient"
ESTABLISHED_PATIENT = "Established patient"
INITIAL_VISIT = "Initial visit"
SUBSEQUENT_VISIT = "Subsequent visit"
DISCHARGE = "Discharge"
CONSULTATION = "Consultation"
SAME_DAY_STAY = "Admitted and discharged the same day"
VISIT_TYPES = (
    ESTABLISHED_PATIENT,
    NEW_PATIENT,
    INITIAL_VISIT,
    SUBSEQUENT_VISIT,
    DISCHARGE,
    CONSULTATION,
    SAME_DAY_STAY,
)
VISIT_TYPE_BY_FAMILY: dict[str, str] = {
    "office_new": NEW_PATIENT,
    "office_established": ESTABLISHED_PATIENT,
    "office_consult": CONSULTATION,
    "nursing_initial": INITIAL_VISIT,
    "nursing_subsequent": SUBSEQUENT_VISIT,
    "nursing_discharge": DISCHARGE,
    "inpatient_initial": INITIAL_VISIT,
    "inpatient_subsequent": SUBSEQUENT_VISIT,
    "inpatient_same_day": SAME_DAY_STAY,
    "inpatient_discharge": DISCHARGE,
    "inpatient_consult": CONSULTATION,
    "home_new": NEW_PATIENT,
    "home_established": ESTABLISHED_PATIENT,
}


FACILITY_FAMILIES = frozenset(family.id for family in EM_FAMILIES if family.id.startswith(FACILITY_PREFIXES))
SIBLING_FAMILIES: Mapping[str, str] = MappingProxyType(
    {
        "office_new": "office_established",
        "office_established": "office_new",
        "home_new": "home_established",
        "home_established": "home_new",
        "nursing_initial": "nursing_subsequent",
        "nursing_subsequent": "nursing_initial",
        "inpatient_initial": "inpatient_subsequent",
        "inpatient_subsequent": "inpatient_initial",
    }
)
_FAMILY_BY_ID = {family.id: family for family in EM_FAMILIES}


class VisitRulesUnavailable(LookupError):
    pass


@dataclass(frozen=True)
class EmComparison:
    direction: Direction
    billed: str | None
    supported: str | None
    family: str | None
    level_difference: int = 0


def codes_of_families(*family_ids: str) -> frozenset[str]:
    return frozenset(level.code for family in EM_FAMILIES if family.id in family_ids for level in family.levels)


def em_position(code: str) -> tuple[EmFamily, int] | None:
    return _BY_CODE.get(code.strip().upper())


def is_em_code(code: str) -> bool:
    return em_position(code) is not None


def is_facility_visit(code: str) -> bool:
    position = em_position(code)
    return position is not None and position[0].id in FACILITY_FAMILIES


def visit_rules_gap(service_date: date) -> str | None:
    return VISIT_RULES_GAP if service_date < VISIT_RULES_FROM else None


def require_visit_rules(service_date: date) -> None:
    gap = visit_rules_gap(service_date)
    if gap is not None:
        raise VisitRulesUnavailable(gap)


def visit_type_of(code: str) -> str | None:
    position = em_position(code)
    return VISIT_TYPE_BY_FAMILY.get(position[0].id) if position else None


def visit_type_family_code(
    code: str, visit_type: str, *, minutes: int | None, by_time: bool, service_date: date | None = None
) -> str | None:
    position = em_position(code)
    sibling_id = SIBLING_FAMILIES.get(position[0].id) if position else None
    if position is None or sibling_id is None or VISIT_TYPE_BY_FAMILY[sibling_id] != visit_type:
        return None
    sibling = _FAMILY_BY_ID[sibling_id]
    mdm = position[0].levels[position[1]].mdm
    timed = code_by_time(sibling, minutes, service_date=service_date) if by_time and minutes is not None else None
    return higher_em(timed, code_by_mdm(sibling, mdm) if mdm in MDM_LEVELS else None)


def is_accept_only(billed: str | None, supported: str | None) -> bool:
    return (billed, supported) in ACCEPT_ONLY_LEVEL_CHANGES


def em_ladder(code: str) -> tuple[tuple[str, str], ...]:
    position = em_position(code)
    if position is None:
        return ()
    return tuple((level.code, level.mdm) for level in position[0].levels)


def describe_em(code: str) -> str | None:
    position = em_position(code)
    if position is None:
        return None
    family, index = position
    level = family.levels[index]
    return f"{family.label} · {level.mdm}" if level.mdm else family.label


def compare_em(billed: str | None, supported: str | None) -> EmComparison:
    billed_at = em_position(billed) if billed else None
    supported_at = em_position(supported) if supported else None
    if supported_at is None:
        return EmComparison("not_applicable", billed, supported, billed_at[0].label if billed_at else None)
    family = supported_at[0].label
    if billed_at is None:
        return EmComparison("add", billed, supported, family)
    if billed_at[0].id != supported_at[0].id:
        return EmComparison("replace", billed, supported, family)
    difference = billed_at[1] - supported_at[1]
    if difference == 0:
        return EmComparison("keep", billed, supported, family)
    return EmComparison("lower" if difference > 0 else "raise", billed, supported, family, difference)


def levels_too_high(billed: str, supported: str | None) -> int:
    billed_at, supported_at = em_position(billed), em_position(supported) if supported else None
    if billed_at is None or supported_at is None:
        return 0
    if billed_at[0].id == supported_at[0].id:
        return max(billed_at[1] - supported_at[1], 0)
    levels = [family.levels[index].mdm for family, index in (billed_at, supported_at)]
    if not all(level in LEVEL_ORDER for level in levels):
        return 0
    return max(LEVEL_ORDER.index(levels[0]) - LEVEL_ORDER.index(levels[1]), 0)


def mdm_by_two_of_three(problems: str, data: str, risk: str) -> str:
    ranks = sorted(MDM_LEVELS.index(level) for level in (problems, data, risk))
    return MDM_LEVELS[ranks[1]]


def code_by_mdm(family: EmFamily, level: str) -> str | None:
    rank = MDM_LEVELS.index(level)
    leveled = [item for item in family.levels if item.mdm in MDM_LEVELS]
    if not leveled:
        return None
    reached = [item for item in leveled if MDM_LEVELS.index(item.mdm) <= rank]
    return (reached[-1] if reached else leveled[0]).code


def code_by_time(family: EmFamily, minutes: int, *, service_date: date | None = None) -> str | None:
    timed = [
        (threshold, item.code)
        for item in family.levels
        if (threshold := _time_threshold(minutes_on(item.code, item.minutes, service_date))) is not None
    ]
    reached = [code for threshold, code in timed if threshold <= minutes]
    return reached[-1] if reached else None


def highest_supported(
    code: str, *, mdm: str | None, minutes: int | None, service_date: date | None = None
) -> str | None:
    position = em_position(code)
    if position is None:
        return None
    family = position[0]
    by_mdm = code_by_mdm(family, mdm) if mdm in MDM_LEVELS else None
    by_time = code_by_time(family, minutes, service_date=service_date) if minutes is not None else None
    reached = [found for found in (by_mdm, by_time) if found is not None]
    return max(reached, key=_level_index) if reached else None


def level_of(code: str) -> EmLevel | None:
    position = em_position(code)
    return position[0].levels[position[1]] if position else None


def minutes_needed(code: str, *, service_date: date | None = None) -> int | None:
    level = level_of(code)
    return _time_threshold(minutes_on(level.code, level.minutes, service_date)) if level else None


def step_up(code: str, steps: int = 1) -> str | None:
    position = em_position(code)
    if position is None:
        return None
    family, index = position
    target = index + steps
    return family.levels[target].code if 0 <= target < len(family.levels) else None


def higher_em(first: str | None, second: str | None) -> str | None:
    if first is None or second is None:
        return first or second
    return second if lower_em(first, second) == first and second != first and _same_family(first, second) else first


def lower_em(first: str, second: str | None) -> str:
    if second is None:
        return first
    first_at, second_at = em_position(first), em_position(second)
    if first_at is None or second_at is None or first_at[0].id != second_at[0].id:
        return first
    return second if second_at[1] < first_at[1] else first


def _same_family(first: str, second: str) -> bool:
    first_at, second_at = em_position(first), em_position(second)
    return first_at is not None and second_at is not None and first_at[0].id == second_at[0].id


def _level_index(code: str) -> int:
    position = em_position(code)
    return position[1] if position else -1


def _time_threshold(minutes: str) -> int | None:
    text = minutes.strip().lower()
    found = _FIRST_NUMBER.search(text)
    if found is None:
        return None
    if text.endswith(_OR_LESS):
        return 0
    value = int(found[0])
    return value + 1 if text.startswith(_OVER) else value
