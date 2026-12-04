from __future__ import annotations

from gold_cases import GoldCase, Mdm

from app.codes.billing_codes import Code
from app.codes.em import (
    EM_FAMILIES,
    EmFamily,
    code_by_mdm,
    code_by_time,
    compare_em,
    em_position,
    is_em_code,
    mdm_by_two_of_three,
)
from app.codes.places import setting_for
from app.codes.telehealth import SETTING_FAMILIES

__all__ = [
    "TELEHEALTH_MODIFIERS",
    "billed_pattern",
    "code_by_mdm",
    "code_by_time",
    "constructed_code",
    "expected_family",
    "first_em",
    "mdm_level",
    "time_decides",
]

TELEHEALTH_MODIFIERS = frozenset({"95", "93"})
FAMILY_BY_VISIT = {
    ("office", "New patient"): "office_new",
    ("office", "Established patient"): "office_established",
    ("telehealth", "New patient"): "office_new",
    ("telehealth", "Established patient"): "office_established",
    ("nursing_facility", "New patient"): "nursing_initial",
    ("nursing_facility", "Established patient"): "nursing_subsequent",
}
PATTERNS = {0: "correct", 1: "one_high", 2: "two_high", -1: "one_low", -2: "two_low"}


def mdm_level(mdm: Mdm) -> str:
    return mdm_by_two_of_three(mdm.problems, mdm.data, mdm.risk)


def expected_family(case: GoldCase) -> EmFamily | None:
    setting = setting_for(case.visit.place_of_service)
    billed = em_position(first_em(case.billed) or "")
    if setting == "telehealth" and billed is not None and billed[0].id in SETTING_FAMILIES:
        return billed[0]
    family_id = FAMILY_BY_VISIT.get((setting, case.visit.visit_type))
    return next((family for family in EM_FAMILIES if family.id == family_id), None)


def constructed_code(case: GoldCase, family: EmFamily) -> str | None:
    if case.mdm is None:
        return None
    by_mdm = code_by_mdm(family, mdm_level(case.mdm))
    by_time = code_by_time(family, case.total_minutes) if case.total_minutes else None
    if by_time is None or by_mdm is None:
        return by_time or by_mdm
    return by_time if _index(by_time) > _index(by_mdm) else by_mdm


def time_decides(case: GoldCase, family: EmFamily) -> bool:
    if case.mdm is None or not case.total_minutes:
        return False
    by_time = code_by_time(family, case.total_minutes)
    by_mdm = code_by_mdm(family, mdm_level(case.mdm))
    return by_time is not None and (by_mdm is None or _index(by_time) > _index(by_mdm))


def first_em(codes: tuple[Code, ...]) -> str | None:
    return next((code.code for code in codes if code.type == "CPT" and is_em_code(code.code)), None)


def billed_pattern(case: GoldCase) -> str:
    billed, expected = first_em(case.billed), first_em(case.expected)
    if expected is None:
        return "not_separately_billable" if billed else "no_visit_code"
    if billed is None:
        return "visit_code_missing"
    comparison = compare_em(billed, expected)
    if comparison.direction == "replace":
        return "other_family"
    return PATTERNS.get(comparison.level_difference, f"{comparison.level_difference:+d}_levels")


def _index(code: str) -> int:
    position = em_position(code)
    return position[1] if position else -1
