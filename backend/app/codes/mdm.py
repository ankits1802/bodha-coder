from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Literal, get_args

from app.codes.em import MDM_LEVELS, mdm_by_two_of_three

__all__ = [
    "ASSESSED_ONLY_CEILING",
    "DATA_KINDS",
    "DRUG_DECISIONS",
    "DRUG_DECISION_WORDS",
    "ELEMENTS",
    "ELEMENT_NEEDS",
    "PROBLEM_CATEGORIES",
    "PROBLEM_LEVELS",
    "RISK_KINDS",
    "RISK_KIND_LABELS",
    "RISK_LEVELS",
    "DataCounts",
    "DataKind",
    "DrugDecision",
    "Element",
    "ProblemCategory",
    "RiskKind",
    "data_level",
    "higher_level",
    "level_rank",
    "mdm_level",
    "problems_level",
    "risk_level",
]

ProblemCategory = Literal[
    "self_limited",
    "stable_chronic",
    "acute_uncomplicated",
    "stable_acute",
    "chronic_progressing",
    "undiagnosed_uncertain",
    "acute_systemic",
    "acute_complicated_injury",
    "chronic_severe",
    "threat_to_life",
]
DataKind = Literal[
    "test_result",
    "test_ordered",
    "external_note",
    "independent_historian",
    "independent_interpretation",
    "external_discussion",
]
RiskKind = Literal[
    "prescription_drug",
    "otc_drug",
    "minor_surgery",
    "physical_therapy",
    "minor_surgery_with_risk",
    "elective_major_surgery",
    "sdoh_limiting",
    "intensive_monitoring_drug",
    "elective_major_surgery_with_risk",
    "emergency_major_surgery",
    "hospitalization",
    "dnr_or_deescalation",
    "parenteral_controlled_substance",
]
DrugDecision = Literal["start", "stop", "change", "continue"]
Element = Literal["problems", "data", "risk"]

PROBLEM_CATEGORIES: tuple[str, ...] = get_args(ProblemCategory)
DATA_KINDS: tuple[str, ...] = get_args(DataKind)
RISK_KINDS: tuple[str, ...] = get_args(RiskKind)
DRUG_DECISIONS: tuple[str, ...] = get_args(DrugDecision)
ELEMENTS: tuple[Element, ...] = get_args(Element)
DRUG_DECISION_WORDS: Mapping[str, str] = MappingProxyType(
    {
        "start": "start",
        "started": "start",
        "begin": "start",
        "initiate": "start",
        "add": "start",
        "added": "start",
        "stop": "stop",
        "stopped": "stop",
        "discontinue": "stop",
        "discontinued": "stop",
        "hold": "stop",
        "change": "change",
        "changed": "change",
        "increase": "change",
        "increased": "change",
        "decrease": "change",
        "decreased": "change",
        "adjust": "change",
        "taper": "change",
        "switch": "change",
        "continue": "continue",
        "continued": "continue",
    }
)

STRAIGHTFORWARD, LOW, MODERATE, HIGH = MDM_LEVELS
ASSESSED_ONLY_CEILING = LOW
LIMITED_TESTS_AND_NOTES = 2
MODERATE_CATEGORY_ONE = 3
EXTENSIVE_CATEGORIES = 2
PAIRED_CATEGORIES: Mapping[str, str] = MappingProxyType({"self_limited": LOW, "stable_chronic": MODERATE})

PROBLEM_LEVELS: Mapping[str, str] = MappingProxyType(
    {
        "self_limited": STRAIGHTFORWARD,
        "stable_chronic": LOW,
        "acute_uncomplicated": LOW,
        "stable_acute": LOW,
        "chronic_progressing": MODERATE,
        "undiagnosed_uncertain": MODERATE,
        "acute_systemic": MODERATE,
        "acute_complicated_injury": MODERATE,
        "chronic_severe": HIGH,
        "threat_to_life": HIGH,
    }
)
RISK_LEVELS: Mapping[str, str] = MappingProxyType(
    {
        "otc_drug": LOW,
        "minor_surgery": LOW,
        "physical_therapy": LOW,
        "prescription_drug": MODERATE,
        "minor_surgery_with_risk": MODERATE,
        "elective_major_surgery": MODERATE,
        "sdoh_limiting": MODERATE,
        "intensive_monitoring_drug": HIGH,
        "elective_major_surgery_with_risk": HIGH,
        "emergency_major_surgery": HIGH,
        "hospitalization": HIGH,
        "dnr_or_deescalation": HIGH,
        "parenteral_controlled_substance": HIGH,
    }
)
RISK_KIND_LABELS: Mapping[str, str] = MappingProxyType(
    {
        "prescription_drug": "Prescription drug management",
        "otc_drug": "Over-the-counter drugs",
        "minor_surgery": "Minor surgery without risk factors",
        "physical_therapy": "Physical or occupational therapy",
        "minor_surgery_with_risk": "Minor surgery with risk factors",
        "elective_major_surgery": "Elective major surgery without risk factors",
        "sdoh_limiting": "Diagnosis or treatment limited by social determinants of health",
        "intensive_monitoring_drug": "Drug therapy needing intensive monitoring for toxicity",
        "elective_major_surgery_with_risk": "Elective major surgery with risk factors",
        "emergency_major_surgery": "Emergency major surgery",
        "hospitalization": "Decision about hospitalization or escalating hospital care",
        "dnr_or_deescalation": "Decision not to resuscitate or to de-escalate care",
        "parenteral_controlled_substance": "Parenteral controlled substances",
    }
)
ELEMENT_NEEDS: Mapping[str, Mapping[str, str]] = MappingProxyType(
    {
        "problems": MappingProxyType(
            {
                STRAIGHTFORWARD: "one self-limited or minor problem, with its assessment and plan",
                LOW: "one stable chronic illness or one acute uncomplicated illness, with its assessment and plan",
                MODERATE: "one chronic illness with exacerbation, progression or side effects of treatment, or two "
                "stable chronic illnesses, each with its own assessment and plan",
                HIGH: "a chronic illness with severe exacerbation, or an illness that threatens life or bodily "
                "function, with its assessment and plan",
            }
        ),
        "data": MappingProxyType(
            {
                STRAIGHTFORWARD: "minimal or no data",
                LOW: "two unique tests or outside records reviewed or ordered, or a history from an independent "
                "historian",
                MODERATE: "three unique tests, outside records or an independent historian, or an independent "
                "interpretation of a test, or a discussion of management with an outside physician",
                HIGH: "two of: three unique tests, outside records or an independent historian; an independent "
                "interpretation of a test; a discussion of management with an outside physician",
            }
        ),
        "risk": MappingProxyType(
            {
                STRAIGHTFORWARD: "minimal risk from the management",
                LOW: "low-risk management such as an over-the-counter drug or physical therapy",
                MODERATE: "prescription drug management: a named drug, the decision made today and its effect on "
                "the condition assessed",
                HIGH: "a decision about hospitalization, emergency or high-risk surgery, de-escalation of care, or "
                "drug therapy needing intensive monitoring for toxicity",
            }
        ),
    }
)


@dataclass(frozen=True)
class DataCounts:
    tests: int = 0
    notes: int = 0
    historian: bool = False
    interpretation: bool = False
    discussion: bool = False


def level_rank(level: str) -> int:
    return MDM_LEVELS.index(level)


def higher_level(first: str, second: str) -> str:
    return first if level_rank(first) >= level_rank(second) else second


def problems_level(addressed: Iterable[str], assessed_only: Iterable[str] = ()) -> str | None:
    counted = _addressed_level(list(addressed))
    seen = [PROBLEM_LEVELS[category] for category in assessed_only]
    capped = [
        level if level_rank(level) <= level_rank(ASSESSED_ONLY_CEILING) else ASSESSED_ONLY_CEILING for level in seen
    ]
    levels = [level for level in (counted, *capped) if level is not None]
    if not levels:
        return None
    best = levels[0]
    for level in levels[1:]:
        best = higher_level(best, level)
    return best


def data_level(counts: DataCounts) -> str:
    category_one = counts.tests + counts.notes + int(counts.historian)
    categories = sum((category_one >= MODERATE_CATEGORY_ONE, counts.interpretation, counts.discussion))
    if categories >= EXTENSIVE_CATEGORIES:
        return HIGH
    if categories:
        return MODERATE
    if counts.tests + counts.notes >= LIMITED_TESTS_AND_NOTES or counts.historian:
        return LOW
    return STRAIGHTFORWARD


def risk_level(levels: Iterable[str]) -> str:
    best = STRAIGHTFORWARD
    for level in levels:
        best = higher_level(best, level)
    return best


def mdm_level(problems: str | None, data: str, risk: str) -> str | None:
    if problems is None:
        return None
    return mdm_by_two_of_three(problems, data, risk)


def _addressed_level(categories: list[str]) -> str | None:
    if not categories:
        return None
    best = STRAIGHTFORWARD
    for category in categories:
        best = higher_level(best, PROBLEM_LEVELS[category])
    for category, level in PAIRED_CATEGORIES.items():
        if categories.count(category) >= 2:
            best = higher_level(best, level)
    return best
