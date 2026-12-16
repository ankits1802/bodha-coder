from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from types import MappingProxyType

from app.ai.contracts import DataEvidence, DiagnosisFinding, EmReview, RiskEvidence
from app.codes.mdm import (
    ASSESSED_ONLY_CEILING,
    CONVENTION_RISK_KINDS,
    DRUG_DECISIONS,
    RISK_KIND_LABELS,
    RISK_KINDS,
    RISK_LEVELS,
    DataCounts,
    data_level,
    mdm_level,
    risk_level,
)
from app.core.quotes import folded_text
from app.services.clinical_words import (
    DOSE,
    RESPONSE_WORDS,
    SYMPTOM_ASSESSED,
    SYMPTOM_WORDS,
    measured,
    without_words,
)
from app.services.counted_items import REPEATED, UNKNOWN_KIND, CountedItem, present_quotes
from app.services.drug_names import is_named_drug
from app.services.em_problems import counted_problems_level, problem_items, unlisted_diagnoses
from app.services.morbidities import CONVENTION_OFF, changed_drugs, morbidity_reason, with_morbidity
from app.services.wound_risk import debrides_many_wounds

__all__ = [
    "EvidenceCount",
    "count_evidence",
    "counted_labels",
    "effect_assessed",
    "is_total_time",
]

LOW = ASSESSED_ONLY_CEILING
INTERNAL_RECORDS = re.compile(
    r"\b(nursing|nurses?|mar|medication administration|staff|care plan|flow ?sheets?|vital signs? log)\b"
)
STAFF = re.compile(r"\b(staff|nurses?|nursing|aides?|cna|lpn|lvn|rn|don|adon)\b")
NOT_EXTERNAL_SOURCES = re.compile(
    r"\b(family|daughter|son|wife|husband|spouse|sister|brother|mother|father|parents?|child|children|grand\w*|"
    r"niece|nephew|relatives?|friends?|caregivers?|patient|staff|nurses?|nursing|aides?|cna|lpn|lvn|rn|don|adon)\b"
)
PATIENT_WORDS = frozenset({"patient", "pt", "self", "resident", "the", "s"})
MINUTE_UNIT = r"(?:min|mins|minute|minutes)"
TOTAL_STATEMENTS = re.compile(
    r"\btotal (?:(?:[a-z]+ ){0,8}?time|of)\b\D*?\b(\d+)\b"
    rf"|\btotal (\d+) {MINUTE_UNIT}\b"
    rf"|\b(\d+) {MINUTE_UNIT} (?:in )?total\b"
)
TEST_KINDS = ("test_result", "test_ordered")
DECIDED_KINDS = frozenset({"dnr_or_deescalation"})
WOUND_KINDS = frozenset({"chronic_wound_debridement"})
KIND_WORDS: Mapping[str, re.Pattern[str]] = MappingProxyType(
    {
        "iv_fluids": re.compile(r"\b(iv|intravenous|ivf|normal saline|ns|lr|lactated ringer\w*|d5w|d5|bolus|clysis)\b"),
        "medication_review": re.compile(r"\b(review\w*|reconcil\w*)\b"),
        "referral": re.compile(r"\b(refer\w*|consult\w*)\b"),
    }
)
RISK_DECISION = re.compile(
    r"\b(discuss|decid|decision|elect|chose|choose|agree|declin|refus|recommend|consider|prefer|wish|chang|"
    r"transition|hospice|comfort|palliative|goals? of care|de ?escalat|withdraw|withhold|stop|forgo)"
)

INTERNAL = "internal_record"
STAFF_HISTORIAN = "staff_historian"
NOT_EXTERNAL = "not_external"
NO_DRUG = "no_drug_named"
NO_DECISION = "no_decision"
NO_EFFECT = "no_effect_assessed"
NOT_TOTAL = "not_total_time"
TEMPLATED_TIME = "templated_time"
PATIENT_HISTORY = "patient_history"
NOT_DECIDED = "not_decided"
NO_WOUNDS = "wounds_not_shown"
NOT_SHOWN = "kind_not_shown"
CONTINUE = "continue"


@dataclass(frozen=True)
class EvidenceCount:
    problems: str | None
    data: str
    risk: str
    minutes: int | None
    items: tuple[CountedItem, ...]
    service_date: date | None = None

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


def count_evidence(
    em: EmReview,
    *,
    templated_time: bool = False,
    diagnoses: Sequence[DiagnosisFinding] = (),
    conventions: bool = True,
    service_date: date | None = None,
) -> EvidenceCount:
    listed = problem_items(em.problems)
    drugs = changed_drugs(em.risk)
    morbidity = morbidity_reason(listed, em.problems, counted=conventions, code=em.code, drugs=drugs)
    problems = with_morbidity(listed, morbidity)
    unlisted = unlisted_diagnoses(diagnoses, em)
    tally = _DataTally()
    data = [_data(item, tally) for item in em.data]
    risk = [_risk(item, conventions=conventions) for item in em.risk]
    time = _time(em, templated=templated_time)
    return EvidenceCount(
        problems=counted_problems_level(problems),
        data=data_level(tally.counts()),
        risk=risk_level(item.level for item in risk if item.counted and item.level),
        minutes=em.time_minutes if time is not None and time.counted else None,
        items=tuple([*problems, *unlisted, *data, *risk, *([time] if time else [])]),
        service_date=service_date,
    )


def effect_assessed(effect_quote: str, drug: str, decision: str = "") -> bool:
    text = without_words(folded_text(effect_quote), folded_text(drug).split())
    if RESPONSE_WORDS.search(text):
        return True
    if measured(text):
        return True
    if not SYMPTOM_WORDS.search(text):
        return False
    return decision != CONTINUE or bool(SYMPTOM_ASSESSED.search(DOSE.sub(" ", text)))


def is_total_time(quote: str, minutes: int) -> bool:
    stated = {number for found in TOTAL_STATEMENTS.finditer(folded_text(quote)) for number in found.groups()}
    return str(minutes) in stated


def _data(item: DataEvidence, tally: _DataTally) -> CountedItem:
    rule = _DATA_RULES.get(item.kind)
    why = rule(item, tally) if rule else UNKNOWN_KIND
    label = item.item or item.source
    return CountedItem("data", item.kind, label, present_quotes(item.quote, item.reason_quote), None, not why, why)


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
    source = set(folded_text(item.source).split())
    if source and source <= PATIENT_WORDS:
        return PATIENT_HISTORY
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


def _risk(item: RiskEvidence, *, conventions: bool) -> CountedItem:
    label = item.drug or RISK_KIND_LABELS.get(item.kind, item.kind)
    quotes = present_quotes(item.quote, item.effect_quote)
    why = UNKNOWN_KIND if item.kind not in RISK_KINDS else _not_shown(item, quotes, conventions=conventions)
    if why:
        return CountedItem("risk", item.kind, label, quotes, None, False, why)
    if item.kind != "prescription_drug":
        return CountedItem("risk", item.kind, label, quotes, RISK_LEVELS[item.kind], True)
    if not is_named_drug(item.drug, item.quote):
        return CountedItem("risk", item.kind, label, quotes, None, False, NO_DRUG)
    if item.decision not in DRUG_DECISIONS:
        return CountedItem("risk", item.kind, label, quotes, None, False, NO_DECISION)
    if not item.effect_quote.strip() or not effect_assessed(item.effect_quote, item.drug, item.decision):
        return CountedItem("risk", item.kind, label, quotes, LOW, True, NO_EFFECT)
    return CountedItem("risk", item.kind, label, quotes, RISK_LEVELS[item.kind], True)


def _not_shown(item: RiskEvidence, quotes: tuple[str, ...], *, conventions: bool) -> str:
    if item.kind in CONVENTION_RISK_KINDS and not conventions:
        return CONVENTION_OFF
    if item.kind in DECIDED_KINDS and not RISK_DECISION.search(folded_text(item.quote)):
        return NOT_DECIDED
    if item.kind in WOUND_KINDS and not debrides_many_wounds(" ".join(quotes)):
        return NO_WOUNDS
    if item.kind in KIND_WORDS and not KIND_WORDS[item.kind].search(folded_text(item.quote)):
        return NOT_SHOWN
    return ""


def _time(em: EmReview, *, templated: bool) -> CountedItem | None:
    if em.time_minutes is None:
        return None
    label = f"{em.time_minutes} minutes"
    quotes = present_quotes(em.time_quote)
    if not is_total_time(em.time_quote, em.time_minutes):
        return CountedItem("time", "total_time", label, quotes, None, False, NOT_TOTAL)
    if templated:
        return CountedItem("time", "total_time", label, quotes, None, False, TEMPLATED_TIME)
    return CountedItem("time", "total_time", label, quotes, None, True)


def counted_labels(items: Iterable[CountedItem], element: str) -> list[str]:
    return [item.label for item in items if item.element == element and item.counted and item.label]
