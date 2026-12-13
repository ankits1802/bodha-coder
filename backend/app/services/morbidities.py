from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import replace

from app.ai.contracts import ProblemEvidence, RiskEvidence
from app.codes.em import MDM_LEVELS, is_facility_visit
from app.codes.mdm import MULTIPLE_MORBIDITIES, level_rank
from app.core.quotes import folded_text
from app.services.clinical_words import DOSE
from app.services.conditions import same_condition
from app.services.counted_items import CountedItem
from app.services.drug_names import drug_name_words, is_named_drug

__all__ = [
    "CONVENTION_OFF",
    "MIN_INTENSIVE_CONDITIONS",
    "NOT_FACILITY",
    "NOT_INTENSIVE",
    "active_change",
    "changed_drugs",
    "morbidity_reason",
    "with_morbidity",
]

MIN_INTENSIVE_CONDITIONS = 3
SERIOUS = MDM_LEVELS[2]
NOT_INTENSIVE = "not_intensive"
CONVENTION_OFF = "convention_off"
NOT_FACILITY = "not_facility_visit"
CHANGED = frozenset({"start", "stop", "change"})
DRUG_KINDS = frozenset({"prescription_drug", "intensive_monitoring_drug", "parenteral_controlled_substance"})
CLAUSE_BREAK = re.compile(r"[;,.](?=\s|$)|\n|\band\b|\bthen\b", re.IGNORECASE)
STANDING = re.compile(
    r"\b(continu\w*|resum\w*|maintain\w*|unchanged|same|standing|routine|as before|no changes?|per protocol)\b"
)
PARAMETER = re.compile(
    r"\b(if|when|unless|for)\b.*\b(sbp|dbp|bp|hr|pulse|heart rate|glucose|bs|fsbs|blood sugar|sugar|temp|o2|spo2|"
    r"less than|greater than|below|above)\b|\bparameters?\b"
)
AS_NEEDED = re.compile(r"\bprn\b|\bas needed\b")
HISTORY = re.compile(r"\b(since|prior|previous\w*|history|hx|recent\w*|last|was|were|had|has been|ago|earlier)\b")
DRUG_CHANGE = re.compile(
    r"\b(start\w*|initiat\w*|begin|add|added|adding|stop\w*|discontinu\w*|d c|dc|hold|held|increas\w*|"
    r"decreas\w*|reduc\w*|titrat\w*|taper\w*|wean\w*|switch\w*|chang\w*)\b"
)
TEST_ORDER = re.compile(r"\b(order\w*|obtain\w*|check\w*|draw\w*|send|stat|get)\b")
TEST_WORDS = re.compile(
    r"\b(labs?|cbc|bmp|cmp|bnp|troponins?|inr|ptt|a1c|tsh|ua|urinalysis|cultures?|x rays?|xray|cxr|ct|mri|"
    r"ultrasound|echo\w*|ekg|ecg|doppler|lactate|lactic|abg|vbg|procalcitonin|d dimer|lipase|ammonia|panel|"
    r"potassium|sodium|magnesium|creatinine)\b"
)
ROUTINE = re.compile(r"\b(daily|weekly|monthly|qam|q am|qhs|qid|tid|bid|q \d+ ?h|q\d+h|every)\b")
IV_THERAPY = re.compile(r"\b(iv|intravenous|ivf|picc)\b")
IV_START = re.compile(r"\b(start\w*|initiat\w*|begin|giv\w*|administer\w*|bolus|order\w*|hang)\b")
TRANSFER = re.compile(r"\b(transfer\w*|send|sending|sent)\b(?: \w+){0,4}? (er|ed|emergency|hospital|acute care)\b")


def changed_drugs(risk: Sequence[RiskEvidence]) -> frozenset[str]:
    return frozenset(
        word
        for item in risk
        if item.kind in DRUG_KINDS and item.decision in CHANGED and is_named_drug(item.drug, item.quote)
        for word in drug_name_words(item.drug)
    )


def morbidity_reason(
    items: Sequence[CountedItem],
    problems: Sequence[ProblemEvidence],
    *,
    counted: bool,
    code: str,
    drugs: frozenset[str],
) -> str:
    if not counted:
        return CONVENTION_OFF
    if not is_facility_visit(code):
        return NOT_FACILITY
    chosen: list[ProblemEvidence] = []
    for item, problem in zip(items, problems, strict=True):
        if not _serious(item) or not active_change(problem.plan_quote, drugs):
            continue
        if not any(_overlaps(problem, other) for other in chosen):
            chosen.append(problem)
    return "" if len(chosen) >= MIN_INTENSIVE_CONDITIONS else NOT_INTENSIVE


def with_morbidity(items: Sequence[CountedItem], reason: str) -> list[CountedItem]:
    return [_morbidity(item, reason) for item in items]


def active_change(plan_quote: str, drugs: frozenset[str]) -> bool:
    return any(_changes(folded_text(clause), drugs) for clause in CLAUSE_BREAK.split(plan_quote))


def _changes(clause: str, drugs: frozenset[str]) -> bool:
    if not clause or any(pattern.search(clause) for pattern in (STANDING, PARAMETER, AS_NEEDED, HISTORY)):
        return False
    if DRUG_CHANGE.search(clause) and (DOSE.search(clause) or not drugs.isdisjoint(clause.split())):
        return True
    if TEST_ORDER.search(clause) and TEST_WORDS.search(clause) and not ROUTINE.search(clause):
        return True
    if IV_THERAPY.search(clause) and IV_START.search(clause):
        return True
    return TRANSFER.search(clause) is not None


def _serious(item: CountedItem) -> bool:
    if not item.counted or item.kind == MULTIPLE_MORBIDITIES or item.level is None:
        return False
    return level_rank(item.level) >= level_rank(SERIOUS)


def _overlaps(problem: ProblemEvidence, other: ProblemEvidence) -> bool:
    if same_condition(problem.name, other.name):
        return True
    mine, theirs = folded_text(problem.plan_quote), folded_text(other.plan_quote)
    return mine in theirs or theirs in mine


def _morbidity(item: CountedItem, reason: str) -> CountedItem:
    if item.kind != MULTIPLE_MORBIDITIES or not item.counted or not reason:
        return item
    return replace(item, level=None, counted=False, why=reason)
