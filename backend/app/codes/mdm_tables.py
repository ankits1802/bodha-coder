from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from app.codes.em import MDM_LEVELS

__all__ = [
    "CHECKLIST",
    "CONVENTION_ITEMS",
    "TABLES",
    "TABLE_ITEMS",
    "ChecklistRow",
    "qualifying_rule",
]

STRAIGHTFORWARD, LOW, MODERATE, HIGH = MDM_LEVELS
ANY_ONE = "any one element should qualify"
ANY_TWO = "any two elements should qualify"
MORBIDITIES = "multiple morbidities requiring intensive management"
TABLES: Mapping[str, str] = MappingProxyType({"problems": "Table A", "data": "Table B", "risk": "Table C"})
_DATA_CATEGORIES = (
    "any combination of three of: review of prior external notes from each unique source, review of the result of "
    "each unique test, ordering of each unique test, assessment requiring an independent historian",
    "independent interpretation of a test performed by another physician or other qualified health care professional "
    "(not separately reported)",
    "discussion of management or test interpretation with an external physician, other qualified health care "
    "professional or appropriate source (not separately reported)",
)
TABLE_ITEMS: Mapping[str, Mapping[str, tuple[str, ...]]] = MappingProxyType(
    {
        "problems": MappingProxyType(
            {
                LOW: (
                    "two or more self-limited or minor problems",
                    "one stable chronic illness",
                    "one acute, uncomplicated illness or injury",
                    "one stable, acute illness",
                    "one acute, uncomplicated illness or injury requiring hospital inpatient or observation level of "
                    "care",
                ),
                MODERATE: (
                    "one or more chronic illnesses with exacerbation, progression or side effects of treatment",
                    "two or more stable chronic illnesses",
                    "one undiagnosed new problem with uncertain prognosis",
                    "one acute illness with systemic symptoms",
                    "one acute complicated injury",
                ),
                HIGH: (
                    "one or more chronic illnesses with severe exacerbation, progression or side effects of treatment",
                    "one acute or chronic illness or injury that poses a threat to life or bodily function",
                ),
            }
        ),
        "data": MappingProxyType(
            {
                LOW: (
                    "any combination of two of: review of prior external notes from each unique source, review of "
                    "the result of each unique test, ordering of each unique test",
                    "assessment requiring an independent historian",
                ),
                MODERATE: _DATA_CATEGORIES,
                HIGH: _DATA_CATEGORIES,
            }
        ),
        "risk": MappingProxyType(
            {
                LOW: (
                    "over-the-counter drugs",
                    "minor surgery without identified risk factors",
                    "physical or occupational therapy",
                    "IV fluids",
                    "medication review",
                    "referral",
                ),
                MODERATE: (
                    "prescription drug management",
                    "decision regarding minor surgery with identified patient or procedure risk factors",
                    "decision regarding elective major surgery without identified patient or procedure risk factors",
                    "diagnosis or treatment significantly limited by social determinants of health",
                ),
                HIGH: (
                    "drug therapy requiring intensive monitoring for toxicity",
                    "decision regarding elective major surgery with identified patient or procedure risk factors",
                    "decision regarding emergency major surgery",
                    "decision regarding hospitalization or escalation of hospital-level care",
                    "decision not to resuscitate or to de-escalate care because of poor prognosis",
                    "parenteral controlled substances",
                    "a minimum of four chronic wounds in severe intensity for bone debridement",
                ),
            }
        ),
    }
)
CONVENTION_ITEMS: Mapping[str, Mapping[str, tuple[str, ...]]] = MappingProxyType(
    {
        "problems": MappingProxyType({HIGH: (MORBIDITIES,)}),
        "risk": MappingProxyType({HIGH: (MORBIDITIES,)}),
    }
)


@dataclass(frozen=True)
class ChecklistRow:
    element: str
    label: str
    level: str | None = None
    kinds: frozenset[str] = frozenset()


CHECKLIST: tuple[ChecklistRow, ...] = (
    ChecklistRow("problems", "Stable / uncomplicated", LOW),
    ChecklistRow("problems", "2 Stable Chronic / Complicated / Exacerbated / Undiagnosed New problem", MODERATE),
    ChecklistRow("problems", "Severe Exacerbation / Life threatening / Multiple morbidities", HIGH),
    ChecklistRow("data", "Tests – Order / Review", kinds=frozenset({"test_result", "test_ordered", "external_note"})),
    ChecklistRow("data", "Independent Historian", kinds=frozenset({"independent_historian"})),
    ChecklistRow("data", "Independent test interpretation", kinds=frozenset({"independent_interpretation"})),
    ChecklistRow("data", "Discussion of management with external provider", kinds=frozenset({"external_discussion"})),
    ChecklistRow("risk", "OTC / PT / OT / IV fluids / Medication reviewed / Referral", LOW),
    ChecklistRow("risk", "Prescription drug management / minor procedure", MODERATE),
    ChecklistRow(
        "risk",
        "Multiple morbidities requiring intensive management / Decision for major surgery / Decision for "
        "hospitalisation / Hospital transfer",
        HIGH,
    ),
)


def qualifying_rule(element: str, level: str) -> str:
    return ANY_TWO if element == "data" and level == HIGH else ANY_ONE
