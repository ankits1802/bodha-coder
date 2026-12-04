from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

from app.ai.contracts import DataEvidence, EmReview, ProblemEvidence, RiskEvidence
from app.codes.mdm import (
    ASSESSED_ONLY_CEILING,
    DRUG_DECISIONS,
    PROBLEM_CATEGORIES,
    PROBLEM_LEVELS,
    RISK_KINDS,
    RISK_LEVELS,
    DataCounts,
    data_level,
    level_rank,
    mdm_level,
    problems_level,
    risk_level,
)
from app.core.quotes import folded_text

__all__ = [
    "GENERIC_DRUG_WORDS",
    "CountedItem",
    "EvidenceCount",
    "count_evidence",
    "counted_labels",
    "effect_assessed",
    "is_named_drug",
    "is_total_time",
]

LOW = ASSESSED_ONLY_CEILING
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
GENERIC_PLAN = re.compile(
    r"^(continue( (current|same|all|home))?( (medications|meds|medicines|regimen|plan|management|treatment|care))?"
    r"|no changes?|monitor|continue to monitor|stable"
    r"|(follow up|return|recheck|see)( (in|next|after))?( (a|an|one|two|three|four|six|\d+))?"
    r"( (day|days|week|weeks|month|months|year))?( (prn|as needed))?)$"
)
STATUS_WORDS = frozenset(
    {"stable", "chronic", "controlled", "unchanged", "improved", "improving", "resolved", "baseline", "at", "is", "and"}
)
INTERNAL_RECORDS = re.compile(
    r"\b(nursing|nurses?|mar|medication administration|staff|care plan|flow ?sheets?|vital signs? log)\b"
)
STAFF = re.compile(r"\b(staff|nurses?|nursing|aides?|cna|lpn|rn)\b")
NOT_EXTERNAL_SOURCES = re.compile(
    r"\b(family|daughter|son|wife|husband|spouse|sister|brother|patient|staff|nurses?|nursing|aides?|cna)\b"
)
TOTAL_TIME = re.compile(r"\btotal\b")
RESPONSE_WORDS = re.compile(
    r"\b(goal|control|uncontrol|tolerat|side effect|adverse|respon|improv|worse|better|resolv|relie|effective|"
    r"ineffective|symptom|asymptomatic|upset|nausea|dizz|bleed|rash|drows|sedat|fatigue|cough|edema|swelling|pain|"
    r"exacerbat|flare|seizure|headache|constipat|diarrh|wheez|dyspnea|shortness of breath|agitat|sleep|mood|anxi|"
    r"hallucinat|hypoglyc|hyperglyc|episod)"
)
MEASURES = re.compile(
    r"\b(bp|blood pressure|systolic|diastolic|heart rate|hr|pulse|spo2|oxygen|saturation|temperature|weight|a1c|"
    r"glucose|sugars?|inr|creatinine|egfr|gfr|potassium|sodium|tsh|t4|hemoglobin|hgb|ldl|lipids?|level|levels)\b"
)
DOSE = re.compile(r"\b\d+( \d+)? ?(mg|mcg|g|ml|units?|tablets?|tabs?|capsules?|puffs?|drops?|meq|iu)\b")
NUMBER = re.compile(r"\b\d+\b")
TEST_KINDS = ("test_result", "test_ordered")

NO_ASSESSMENT = "no_assessment"
NO_PLAN = "no_plan"
GENERIC = "generic_plan"
UNKNOWN_KIND = "unknown_kind"
REPEATED = "counted_once"
INTERNAL = "internal_record"
STAFF_HISTORIAN = "staff_historian"
NOT_EXTERNAL = "not_external"
NO_DRUG = "no_drug_named"
NO_DECISION = "no_decision"
NO_EFFECT = "no_effect_assessed"
NOT_TOTAL = "not_total_time"
TEMPLATED_TIME = "templated_time"


@dataclass(frozen=True)
class CountedItem:
    element: str
    kind: str
    label: str
    quotes: tuple[str, ...]
    level: str | None
    counted: bool
    why: str = ""

    def as_json(self) -> dict[str, Any]:
        return {
            "element": self.element,
            "kind": self.kind,
            "label": self.label,
            "quotes": list(self.quotes),
            "level": self.level,
            "counted": self.counted,
            "why": self.why or None,
        }


@dataclass(frozen=True)
class EvidenceCount:
    problems: str | None
    data: str
    risk: str
    minutes: int | None
    items: tuple[CountedItem, ...]

    @property
    def mdm(self) -> str | None:
        return mdm_level(self.problems, self.data, self.risk)

    def level_of(self, element: str) -> str | None:
        return {"problems": self.problems, "data": self.data, "risk": self.risk}.get(element)

    def quotes_for(self, element: str) -> tuple[str, ...]:
        found = [quote for item in self.items if item.element == element and item.counted for quote in item.quotes]
        return tuple(dict.fromkeys(found))

    def quotes(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(quote for item in self.items if item.counted for quote in item.quotes))


@dataclass
class _DataTally:
    tests: set[str] = field(default_factory=set)
    sources: set[str] = field(default_factory=set)
    historian: bool = False
    interpretation: bool = False
    discussion: bool = False

    def counts(self) -> DataCounts:
        return DataCounts(len(self.tests), len(self.sources), self.historian, self.interpretation, self.discussion)


def count_evidence(em: EmReview, *, templated_time: bool = False) -> EvidenceCount:
    problems = [_problem(item) for item in em.problems]
    tally = _DataTally()
    data = [_data(item, tally) for item in em.data]
    risk = [_risk(item) for item in em.risk]
    time = _time(em, templated=templated_time)
    return EvidenceCount(
        problems=_problems_level(problems),
        data=data_level(tally.counts()),
        risk=risk_level(item.level for item in risk if item.counted and item.level),
        minutes=em.time_minutes if time is not None and time.counted else None,
        items=tuple([*problems, *data, *risk, *([time] if time else [])]),
    )


def is_named_drug(name: str, quote: str) -> bool:
    drug = folded_text(name)
    if not drug or drug in GENERIC_DRUG_WORDS or not any(char.isalpha() for char in drug):
        return False
    return f" {drug} " in f" {folded_text(quote)} "


def effect_assessed(effect_quote: str, drug: str) -> bool:
    text = folded_text(effect_quote)
    for word in folded_text(drug).split():
        text = re.sub(rf"\b{re.escape(word)}\b", " ", text)
    if RESPONSE_WORDS.search(text):
        return True
    return bool(MEASURES.search(text)) and bool(NUMBER.search(DOSE.sub(" ", text)))


def is_total_time(quote: str, minutes: int) -> bool:
    text = folded_text(quote)
    return bool(TOTAL_TIME.search(text)) and str(minutes) in NUMBER.findall(text)


def _problems_level(items: list[CountedItem]) -> str | None:
    known = [item for item in items if item.kind in PROBLEM_CATEGORIES and item.why != NO_ASSESSMENT]
    addressed = [item.kind for item in known if item.counted]
    assessed_only = [item.kind for item in known if not item.counted]
    return problems_level(addressed, assessed_only)


def _problem(item: ProblemEvidence) -> CountedItem:
    quotes = tuple(quote for quote in (item.assessment_quote, item.plan_quote) if quote.strip())
    if item.category not in PROBLEM_CATEGORIES:
        return CountedItem("problems", item.category, item.name, quotes, None, False, UNKNOWN_KIND)
    level = PROBLEM_LEVELS[item.category]
    if not item.assessment_quote.strip():
        return CountedItem("problems", item.category, item.name, quotes, None, False, NO_ASSESSMENT)
    capped = level if level_rank(level) <= level_rank(LOW) else LOW
    if not item.plan_quote.strip():
        return CountedItem("problems", item.category, item.name, quotes, capped, False, NO_PLAN)
    if _generic_plan(item):
        return CountedItem("problems", item.category, item.name, quotes, capped, False, GENERIC)
    return CountedItem("problems", item.category, item.name, quotes, level, True)


def _generic_plan(item: ProblemEvidence) -> bool:
    plan = folded_text(item.plan_quote)
    if GENERIC_PLAN.match(plan):
        return True
    return not set(plan.split()) - set(folded_text(item.name).split()) - STATUS_WORDS


def _data(item: DataEvidence, tally: _DataTally) -> CountedItem:
    rule = _DATA_RULES.get(item.kind)
    why = rule(item, tally) if rule else UNKNOWN_KIND
    label = item.item or item.source
    return CountedItem("data", item.kind, label, _present(item.quote, item.reason_quote), None, not why, why)


def _test(item: DataEvidence, tally: _DataTally) -> str:
    key = folded_text(item.item) or folded_text(item.quote)
    if key in tally.tests:
        return REPEATED
    tally.tests.add(key)
    return ""


def _external_note(item: DataEvidence, tally: _DataTally) -> str:
    if INTERNAL_RECORDS.search(folded_text(f"{item.source} {item.item}")):
        return INTERNAL
    key = folded_text(item.source) or folded_text(item.item)
    if key in tally.sources:
        return REPEATED
    tally.sources.add(key)
    return ""


def _historian(item: DataEvidence, tally: _DataTally) -> str:
    if STAFF.search(folded_text(f"{item.source} {item.item}")) and not item.reason_quote.strip():
        return STAFF_HISTORIAN
    if tally.historian:
        return REPEATED
    tally.historian = True
    return ""


def _interpretation(item: DataEvidence, tally: _DataTally) -> str:
    if tally.interpretation:
        return REPEATED
    tally.interpretation = True
    return ""


def _discussion(item: DataEvidence, tally: _DataTally) -> str:
    if NOT_EXTERNAL_SOURCES.search(folded_text(f"{item.source} {item.item}")):
        return NOT_EXTERNAL
    if tally.discussion:
        return REPEATED
    tally.discussion = True
    return ""


_DATA_RULES: Mapping[str, Callable[[DataEvidence, _DataTally], str]] = MappingProxyType(
    {
        "test_result": _test,
        "test_ordered": _test,
        "external_note": _external_note,
        "independent_historian": _historian,
        "independent_interpretation": _interpretation,
        "external_discussion": _discussion,
    }
)


def _risk(item: RiskEvidence) -> CountedItem:
    label = item.drug or item.kind
    quotes = _present(item.quote, item.effect_quote)
    if item.kind not in RISK_KINDS:
        return CountedItem("risk", item.kind, label, quotes, None, False, UNKNOWN_KIND)
    if item.kind != "prescription_drug":
        return CountedItem("risk", item.kind, label, quotes, RISK_LEVELS[item.kind], True)
    if not is_named_drug(item.drug, item.quote):
        return CountedItem("risk", item.kind, label, quotes, None, False, NO_DRUG)
    if item.decision not in DRUG_DECISIONS:
        return CountedItem("risk", item.kind, label, quotes, None, False, NO_DECISION)
    if not item.effect_quote.strip() or not effect_assessed(item.effect_quote, item.drug):
        return CountedItem("risk", item.kind, label, quotes, LOW, True, NO_EFFECT)
    return CountedItem("risk", item.kind, label, quotes, RISK_LEVELS[item.kind], True)


def _time(em: EmReview, *, templated: bool) -> CountedItem | None:
    if em.time_minutes is None:
        return None
    label = f"{em.time_minutes} minutes"
    quotes = _present(em.time_quote)
    if not is_total_time(em.time_quote, em.time_minutes):
        return CountedItem("time", "total_time", label, quotes, None, False, NOT_TOTAL)
    if templated:
        return CountedItem("time", "total_time", label, quotes, None, False, TEMPLATED_TIME)
    return CountedItem("time", "total_time", label, quotes, None, True)


def _present(*quotes: str) -> tuple[str, ...]:
    return tuple(quote for quote in quotes if quote.strip())


def counted_labels(items: Iterable[CountedItem], element: str) -> list[str]:
    return [item.label for item in items if item.element == element and item.counted and item.label]
