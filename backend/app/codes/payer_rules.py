from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date
from functools import partial
from typing import Literal

from app.codes.billing_codes import Code
from app.codes.em import codes_of_families, is_em_code
from app.codes.modifiers import (
    ACO_COMPLEXITY_MODIFIER,
    ATTENDING_HOSPICE_MODIFIER,
    COMPLEXITY_MODIFIER,
    PREVENTIVE_MODIFIER,
    SPLIT_SHARED_MODIFIER,
    UNRELATED_HOSPICE_MODIFIER,
)
from app.codes.places import SKILLED_NURSING_PLACE, TELEHEALTH_PLACES
from app.codes.prolonged import CPT_PROLONGED

__all__ = [
    "AUDIO_ONLY_MODIFIERS",
    "COMPLEXITY_ADD_ON",
    "COMPLEXITY_MODIFIERS",
    "COMPLEXITY_MODIFIER_FROM",
    "COMPLEXITY_WITH_25_EXCEPTIONS",
    "DOWNCODE_LEVELS",
    "PLAN_TYPES",
    "SAME_DAY_REDUCTION_FROM",
    "SEPARATE_VISIT_MODIFIER",
    "TELEHEALTH_FLEXIBILITIES_THROUGH",
    "Payer",
    "PayerClaim",
    "PayerFamily",
    "PayerFlag",
    "PlanType",
    "Rule",
    "Severity",
    "code_labels",
    "payer_flags",
    "payer_for",
]

PlanType = Literal["medicare", "medicare_advantage", "medicaid", "commercial"]
PayerFamily = Literal["cigna"]
Severity = Literal["denial", "risk", "reminder"]
Rule = Literal[
    "telehealth_place",
    "audio_only_place",
    "home_telehealth_ended",
    "complexity_with_25",
    "g2211_replaced",
    "level_downcode_risk",
    "audio_only_risk_adjustment",
    "nursing_incident_to",
    "initial_visit_repeated",
    "prolonged_medicare",
    "prolonged_without_visit",
    "split_shared_place",
    "acp_without_33",
    "acp_visit_without_25",
    "maternity_code_ended",
    "hospice_modifiers_together",
    "same_day_procedure_reduction",
    "family_place",
    "tcm_visit_billed",
    "tcm_place",
    "visit_same_day",
    "admission_same_day",
    "excludes1_pair",
    "manifestation_first",
]

PLAN_TYPES: tuple[PlanType, ...] = ("medicare", "medicare_advantage", "medicaid", "commercial")
FAMILY_NAMES: tuple[tuple[PayerFamily, str], ...] = (("cigna", "cigna"),)
PATIENT_HOME_TELEHEALTH = "10"
HOSPITAL_OUTPATIENT_PLACES = frozenset({"19", "22"})
AUDIO_VIDEO_MODIFIER = "95"
AUDIO_ONLY_MODIFIERS = frozenset({"93", "FQ"})
TELEHEALTH_FLEXIBILITIES_THROUGH = date(2027, 12, 31)
TELEHEALTH_PLACES_FROM = date(2024, 1, 1)
COMPLEXITY_ADD_ON = "G2211"
COMPLEXITY_MODIFIERS = frozenset({COMPLEXITY_MODIFIER, ACO_COMPLEXITY_MODIFIER})
COMPLEXITY_MODIFIER_FROM = date(2027, 1, 1)
COMPLEXITY_EXCEPTIONS_FROM = date(2025, 1, 1)
SEPARATE_VISIT_MODIFIER = "25"
CR_13705_ATTACHMENT_1 = (
    "71271 76706 76977 77063 77067 77078 77080 77081 77085 90460 90461 90471 90472 90473 90474 96156 96158 "
    "96159 96164 96165 96167 96168 97802 97803 97804 99406 99407 99497 99498 G0101 G0102 G0104 G0105 G0106 "
    "G0108 G0109 G0120 G0121 G0124 G0130 G0136 G0141 G0270 G0271 G0296 G0402 G0403 G0404 G0405 G0438 G0439 "
    "G0442 G0443 G0444 G0445 G0446 G0447 G0473 G0513 G0514 P3001 Q0091"
)
VACCINE_ADMINISTRATION = "G0008 G0009 G0010"
COMPLEXITY_WITH_25_EXCEPTIONS = frozenset(CR_13705_ATTACHMENT_1.split() + VACCINE_ADMINISTRATION.split())
DOWNCODE_POLICY_FROM = date(2025, 10, 1)
DOWNCODE_LEVELS = frozenset({"99204", "99205", "99214", "99215", "99244", "99245"})
DOWNCODE_EXEMPT_UNDER_AGE = 1
NON_DISEASE_CHAPTERS = ("R", "Z")
AUDIO_ONLY_RISK_ADJUSTMENT_FROM = date(2026, 1, 1)
OFFICE_VISIT_CODES = codes_of_families("office_new", "office_established")
HOME_VISIT_CODES = codes_of_families("home_new", "home_established")
NURSING_FAMILY_CODES = codes_of_families("nursing_initial", "nursing_subsequent", "nursing_discharge")
ADVANCE_CARE_PLANNING = frozenset({"99497", "99498"})
ANNUAL_WELLNESS_VISITS = frozenset({"G0438", "G0439"})
SAME_DAY_REDUCTION_FROM = date(2027, 1, 1)
SAME_DAY_VISITS = OFFICE_VISIT_CODES


@dataclass(frozen=True, slots=True)
class Payer:
    plan: PlanType | None
    family: PayerFamily | None = None


@dataclass(frozen=True, slots=True)
class PayerClaim:
    codes: tuple[Code, ...]
    patient_age: int | None = None
    supervised_nonphysician: bool = False
    zero_day_global: frozenset[str] = frozenset()


@dataclass(frozen=True, slots=True)
class PayerFlag:
    rule: Rule
    severity: Severity
    codes: tuple[str, ...] = ()
    earlier: date | None = None
    suggested: str | None = None
    others: tuple[str, ...] = ()

    def as_json(self) -> dict[str, object]:
        found: dict[str, object] = {"rule": self.rule, "severity": self.severity, "codes": list(self.codes)}
        if self.earlier is not None:
            found["earlier"] = self.earlier.isoformat()
        if self.suggested is not None:
            found["suggested"] = self.suggested
        if self.others:
            found["others"] = list(self.others)
        return found


@dataclass(frozen=True, slots=True)
class Visit:
    claim: PayerClaim
    place_code: str
    service_date: date
    procedures: tuple[Code, ...]

    def with_modifier(self, modifiers: frozenset[str]) -> tuple[Code, ...]:
        return tuple(code for code in self.procedures if set(code.modifiers) & modifiers)

    def billed(self, codes: frozenset[str]) -> tuple[Code, ...]:
        return tuple(code for code in self.procedures if code.code in codes)


RuleCheck = Callable[[Visit], PayerFlag | None]


def payer_for(plan_type: str | None, name: str | None) -> Payer:
    plan = next((known for known in PLAN_TYPES if known == plan_type), None)
    text = (name or "").casefold()
    family = next((family for family, word in FAMILY_NAMES if word in text), None)
    return Payer(plan, family)


def payer_flags(claim: PayerClaim, payer_type: Payer, place_code: str, service_date: date) -> list[PayerFlag]:
    procedures = tuple(code for code in claim.codes if code.type == "CPT")
    visit = Visit(claim, place_code, service_date, procedures)
    applies = [(plans, family, check) for plans, family, check in RULES if payer_type.plan in plans]
    checks = [check for _, family, check in applies if family in (None, payer_type.family)]
    return [flag for check in checks if (flag := check(visit)) is not None]


def code_labels(codes: Iterable[Code]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(code.label() for code in codes))


def _telehealth_place(visit: Visit) -> PayerFlag | None:
    allowed = TELEHEALTH_PLACES | HOSPITAL_OUTPATIENT_PLACES
    lines = visit.with_modifier(frozenset({AUDIO_VIDEO_MODIFIER}))
    if not lines or visit.place_code in allowed or visit.service_date < TELEHEALTH_PLACES_FROM:
        return None
    return PayerFlag("telehealth_place", "risk", code_labels(lines))


def _audio_only_place(visit: Visit) -> PayerFlag | None:
    allowed = {PATIENT_HOME_TELEHEALTH} | HOSPITAL_OUTPATIENT_PLACES
    lines = visit.with_modifier(AUDIO_ONLY_MODIFIERS)
    if not lines or visit.place_code in allowed:
        return None
    return PayerFlag("audio_only_place", "denial", code_labels(lines))


def _home_telehealth_ended(visit: Visit) -> PayerFlag | None:
    if visit.place_code != PATIENT_HOME_TELEHEALTH or visit.service_date <= TELEHEALTH_FLEXIBILITIES_THROUGH:
        return None
    return PayerFlag("home_telehealth_ended", "risk", code_labels(visit.procedures))


def _complexity_with_25(visit: Visit) -> PayerFlag | None:
    visits = tuple(code for code in visit.with_modifier(frozenset({SEPARATE_VISIT_MODIFIER})) if is_em_code(code.code))
    if visit.service_date < COMPLEXITY_MODIFIER_FROM:
        complexity = visit.billed(frozenset({COMPLEXITY_ADD_ON}))
    else:
        complexity = tuple(code for code in visits if COMPLEXITY_MODIFIERS & set(code.modifiers))
    if not visits or not complexity:
        return None
    excepted = visit.service_date >= COMPLEXITY_EXCEPTIONS_FROM and bool(visit.billed(COMPLEXITY_WITH_25_EXCEPTIONS))
    return None if excepted else PayerFlag("complexity_with_25", "denial", code_labels((*visits, *complexity)))


def _g2211_replaced(visit: Visit) -> PayerFlag | None:
    lines = visit.billed(frozenset({COMPLEXITY_ADD_ON}))
    if not lines or visit.service_date < COMPLEXITY_MODIFIER_FROM:
        return None
    return PayerFlag("g2211_replaced", "denial", code_labels(lines))


def _level_downcode_risk(visit: Visit) -> PayerFlag | None:
    levels = visit.billed(DOWNCODE_LEVELS)
    age = visit.claim.patient_age
    if not levels or visit.service_date < DOWNCODE_POLICY_FROM or (age is not None and age < DOWNCODE_EXEMPT_UNDER_AGE):
        return None
    diagnoses = [code.code for code in visit.claim.codes if code.type == "ICD-10"]
    if not all(code.startswith(NON_DISEASE_CHAPTERS) for code in diagnoses):
        return None
    return PayerFlag("level_downcode_risk", "risk", code_labels(levels))


def _audio_only_risk_adjustment(visit: Visit) -> PayerFlag | None:
    lines = tuple(code for code in visit.with_modifier(AUDIO_ONLY_MODIFIERS) if is_em_code(code.code))
    if not lines or visit.service_date < AUDIO_ONLY_RISK_ADJUSTMENT_FROM:
        return None
    return PayerFlag("audio_only_risk_adjustment", "risk", code_labels(lines))


def _nursing_incident_to(visit: Visit) -> PayerFlag | None:
    visits = tuple(code for code in visit.procedures if is_em_code(code.code))
    if not visits or visit.place_code != SKILLED_NURSING_PLACE or not visit.claim.supervised_nonphysician:
        return None
    return PayerFlag("nursing_incident_to", "reminder", code_labels(visits))


def _split_shared_place(visit: Visit) -> PayerFlag | None:
    shared = visit.with_modifier(frozenset({SPLIT_SHARED_MODIFIER}))
    lines = tuple(code for code in shared if not _split_shared_allowed(code.code, visit.place_code))
    return PayerFlag("split_shared_place", "denial", code_labels(lines)) if lines else None


def _split_shared_allowed(code: str, place_code: str) -> bool:
    if code in HOME_VISIT_CODES:
        return False
    if code in OFFICE_VISIT_CODES:
        return place_code in HOSPITAL_OUTPATIENT_PLACES
    return code not in NURSING_FAMILY_CODES or place_code == SKILLED_NURSING_PLACE


def _acp_without_33(visit: Visit) -> PayerFlag | None:
    planning = visit.billed(ADVANCE_CARE_PLANNING)
    missing = tuple(code for code in planning if PREVENTIVE_MODIFIER not in code.modifiers)
    if not missing or not visit.billed(ANNUAL_WELLNESS_VISITS):
        return None
    return PayerFlag("acp_without_33", "risk", code_labels(missing))


def _hospice_modifiers_together(visit: Visit) -> PayerFlag | None:
    both = frozenset({ATTENDING_HOSPICE_MODIFIER, UNRELATED_HOSPICE_MODIFIER})
    lines = tuple(code for code in visit.procedures if both <= set(code.modifiers))
    return PayerFlag("hospice_modifiers_together", "denial", code_labels(lines)) if lines else None


def _same_day_procedure_reduction(visit: Visit) -> PayerFlag | None:
    visits = visit.billed(SAME_DAY_VISITS)
    minor = visit.billed(visit.claim.zero_day_global)
    if not visits or not minor or visit.service_date < SAME_DAY_REDUCTION_FROM:
        return None
    return PayerFlag("same_day_procedure_reduction", "risk", code_labels((*visits, *minor)))


def _prolonged_as_cpt(visit: Visit, *, severity: Severity) -> PayerFlag | None:
    lines = visit.billed(CPT_PROLONGED)
    return PayerFlag("prolonged_medicare", severity, code_labels(lines)) if lines else None


MEDICARE: frozenset[PlanType | None] = frozenset({"medicare"})
MEDICARE_ADVANTAGE: frozenset[PlanType | None] = frozenset({"medicare_advantage"})
RULES: tuple[tuple[frozenset[PlanType | None], PayerFamily | None, RuleCheck], ...] = (
    (MEDICARE, None, _telehealth_place),
    (MEDICARE, None, _audio_only_place),
    (MEDICARE, None, _home_telehealth_ended),
    (MEDICARE, None, _complexity_with_25),
    (MEDICARE, None, _g2211_replaced),
    (frozenset({"commercial"}), "cigna", _level_downcode_risk),
    (MEDICARE_ADVANTAGE, None, _audio_only_risk_adjustment),
    (MEDICARE, None, _nursing_incident_to),
    (MEDICARE, None, partial(_prolonged_as_cpt, severity="denial")),
    (MEDICARE_ADVANTAGE, None, partial(_prolonged_as_cpt, severity="risk")),
    (MEDICARE, None, _split_shared_place),
    (MEDICARE, None, _acp_without_33),
    (MEDICARE, None, _hospice_modifiers_together),
    (MEDICARE, None, _same_day_procedure_reduction),
)
