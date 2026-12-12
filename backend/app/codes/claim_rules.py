from __future__ import annotations

from collections.abc import Iterable

from app.codes.billing_codes import Code
from app.codes.em import codes_of_families, is_em_code
from app.codes.modifiers import ADVANCE_CARE_PLANNING
from app.codes.payer_rules import SEPARATE_VISIT_MODIFIER, PayerFlag, code_labels
from app.codes.places import HOME_PLACES, INPATIENT_PLACE, NURSING_FACILITY_PLACES, TELEHEALTH_PLACES
from app.codes.prolonged import FIRST_UNIT_MINUTES, PROLONGED_CODES

__all__ = [
    "HOME_VISITS",
    "NURSING_VISITS",
    "TRANSITIONAL_CARE",
    "care_planning_visit_without_25",
    "claim_flags",
    "family_place",
    "prolonged_without_visit",
    "transitional_care_place",
    "transitional_care_with_visit",
]

NURSING_VISITS = codes_of_families("nursing_initial", "nursing_subsequent", "nursing_discharge")
HOME_VISITS = codes_of_families("home_new", "home_established")
TRANSITIONAL_CARE = frozenset({"99495", "99496"})
FACILITY_STAY_PLACES = NURSING_FACILITY_PLACES | {INPATIENT_PLACE, "23"}
PLACES_BY_VISITS: tuple[tuple[frozenset[str], frozenset[str]], ...] = (
    (NURSING_VISITS, NURSING_FACILITY_PLACES | TELEHEALTH_PLACES),
    (HOME_VISITS, HOME_PLACES | TELEHEALTH_PLACES),
)


def claim_flags(codes: Iterable[Code], place_code: str) -> list[PayerFlag]:
    lines = tuple(code for code in codes if code.type == "CPT")
    checks = (
        prolonged_without_visit(lines),
        family_place(lines, place_code),
        transitional_care_with_visit(lines),
        transitional_care_place(lines, place_code),
        care_planning_visit_without_25(lines),
    )
    return [flag for flag in checks if flag is not None]


def prolonged_without_visit(codes: Iterable[Code]) -> PayerFlag | None:
    lines = tuple(code for code in codes if code.type == "CPT")
    billed = {code.code for code in lines}
    prolonged = tuple(code for code in lines if code.code in PROLONGED_CODES)
    alone = tuple(code for code in prolonged if not billed & FIRST_UNIT_MINUTES[code.code].keys())
    return PayerFlag("prolonged_without_visit", "denial", code_labels(alone)) if alone else None


def family_place(codes: Iterable[Code], place_code: str) -> PayerFlag | None:
    lines = tuple(code for code in codes if code.type == "CPT")
    misplaced = tuple(
        code
        for code in lines
        for visits, places in PLACES_BY_VISITS
        if code.code in visits and place_code not in places
    )
    return PayerFlag("family_place", "denial", code_labels(misplaced)) if misplaced else None


def transitional_care_with_visit(codes: Iterable[Code]) -> PayerFlag | None:
    lines = tuple(code for code in codes if code.type == "CPT")
    care = tuple(code for code in lines if code.code in TRANSITIONAL_CARE)
    visits = tuple(code for code in lines if is_em_code(code.code))
    if not care or not visits:
        return None
    return PayerFlag("tcm_visit_billed", "risk", code_labels((*care, *visits)))


def transitional_care_place(codes: Iterable[Code], place_code: str) -> PayerFlag | None:
    care = tuple(code for code in codes if code.type == "CPT" and code.code in TRANSITIONAL_CARE)
    if not care or place_code not in FACILITY_STAY_PLACES:
        return None
    return PayerFlag("tcm_place", "risk", code_labels(care))


def care_planning_visit_without_25(codes: Iterable[Code]) -> PayerFlag | None:
    lines = tuple(code for code in codes if code.type == "CPT")
    if not any(code.code in ADVANCE_CARE_PLANNING for code in lines):
        return None
    visits = tuple(code for code in lines if is_em_code(code.code) and SEPARATE_VISIT_MODIFIER not in code.modifiers)
    return PayerFlag("acp_visit_without_25", "risk", code_labels(visits)) if visits else None
