from __future__ import annotations

from dataclasses import dataclass

from app.ai.contracts import CodeVerdict, EmReview, ManagedDrug, MdmElement, MdmElements
from app.codes.em import (
    code_by_time,
    em_position,
    highest_supported,
    is_em_code,
    lower_em,
    mdm_by_two_of_three,
)

__all__ = [
    "DRUG_RISK_CEILING",
    "GENERIC_DRUG_WORDS",
    "LEAD_DIRECTIONS",
    "SupportedVisit",
    "checked_elements",
    "is_named_drug",
    "supported_visit",
    "visit_reasoning",
]

DRUG_RISK_CEILING = "Low"
LEAD_DIRECTIONS = ("lower", "raise", "replace")
TIME_BASIS = "Time"
RISK_ABOVE_DRUG_CEILING = ("Moderate", "High")
GENERIC_DRUG_WORDS = frozenset(
    {
        "all medications",
        "current",
        "current medications",
        "current meds",
        "current regimen",
        "current therapy",
        "drug",
        "drugs",
        "home medications",
        "home meds",
        "med",
        "medication",
        "medications",
        "medicine",
        "medicines",
        "meds",
        "regimen",
        "same",
        "same medications",
        "therapy",
    }
)
NO_NAMED_DRUG = (
    "Prescription drug management needs each drug named with the decision made about it; the note names none, "
    "so risk is Low."
)
RAIL_MDM = "mdm"
RAIL_TIME = "time"
RAIL_CODE_REVIEW = "code_review"


@dataclass(frozen=True)
class SupportedVisit:
    code: str | None
    mdm: str | None
    elements: MdmElements | None
    rail: str | None
    explanation: str


def is_named_drug(drug: ManagedDrug) -> bool:
    name = " ".join(drug.name.split()).casefold()
    if not name or name in GENERIC_DRUG_WORDS or not any(char.isalpha() for char in name):
        return False
    return bool(drug.decision.strip()) and name in " ".join(drug.quote.split()).casefold()


def checked_elements(em: EmReview) -> MdmElements | None:
    elements = em.mdm_elements
    if elements is None or not em.risk_from_drugs or elements.risk.level not in RISK_ABOVE_DRUG_CEILING:
        return elements
    if any(is_named_drug(drug) for drug in em.drugs_managed):
        return elements
    return elements.model_copy(update={"risk": MdmElement(level=DRUG_RISK_CEILING, reason=NO_NAMED_DRUG)})


def supported_visit(em: EmReview, billed_em: str | None, verdict: CodeVerdict | None) -> SupportedVisit:
    elements = checked_elements(em)
    mdm = mdm_by_two_of_three(elements.problems.level, elements.data.level, elements.risk.level) if elements else None
    mdm = mdm or em.mdm_level
    if not is_em_code(em.code):
        return SupportedVisit(None, mdm, elements, None, "")
    ceiling = _ceiling(em, mdm)
    code = lower_em(em.code, ceiling)
    rail = (RAIL_TIME if em.basis == TIME_BASIS else RAIL_MDM) if code != em.code else None
    reviewed = _reviewed_lower(verdict, billed_em)
    if reviewed is not None and lower_em(code, reviewed) != code:
        code, rail = reviewed, RAIL_CODE_REVIEW
    return SupportedVisit(code, mdm, elements, rail, _explanation(rail, mdm, elements, em, verdict))


def visit_reasoning(billed: str | None, supported: str | None, direction: str, because: str) -> str:
    if not billed or not supported or direction not in LEAD_DIRECTIONS or not because:
        return because
    return f"Billed {billed}; the note supports {supported} because {_clause(because)}"


def _ceiling(em: EmReview, mdm: str | None) -> str | None:
    if em.basis != TIME_BASIS:
        return highest_supported(em.code, mdm=mdm, minutes=em.time_minutes)
    position = em_position(em.code)
    if position is None or em.time_minutes is None:
        return None
    return code_by_time(position[0], em.time_minutes)


def _reviewed_lower(verdict: CodeVerdict | None, billed_em: str | None) -> str | None:
    if verdict is None or billed_em is None or verdict.verdict != "lower" or not verdict.suggested_code:
        return None
    suggested = verdict.suggested_code.strip().upper()
    return suggested if lower_em(billed_em, suggested) == suggested and suggested != billed_em else None


def _explanation(
    rail: str | None, mdm: str | None, elements: MdmElements | None, em: EmReview, verdict: CodeVerdict | None
) -> str:
    if rail == RAIL_CODE_REVIEW and verdict is not None:
        return verdict.reason
    if rail == RAIL_TIME:
        return f"the documented total time of {em.time_minutes} minutes supports no higher level."
    if rail == RAIL_MDM and elements is not None:
        return f"the documented MDM is {mdm} (2 of 3 elements). {_elements_text(elements)}"
    if rail == RAIL_MDM:
        return f"the documented MDM is {mdm}."
    return ""


def _elements_text(elements: MdmElements) -> str:
    parts = (("Problems", elements.problems), ("Data", elements.data), ("Risk", elements.risk))
    return " ".join(f"{label} {item.level}: {item.reason}".strip() for label, item in parts)


def _clause(text: str) -> str:
    stripped = text.strip()
    if len(stripped) > 1 and stripped[0].isupper() and stripped[1].islower():
        return stripped[0].lower() + stripped[1:]
    return stripped
