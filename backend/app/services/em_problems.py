from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import replace

from app.ai.contracts import DiagnosisFinding, EmReview, ProblemEvidence
from app.codes.em import MDM_LEVELS
from app.codes.mdm import ASSESSED_ONLY_CEILING, PROBLEM_CATEGORIES, PROBLEM_LEVELS, level_rank, problems_level
from app.core.quotes import folded_text
from app.services.clinical_words import RESPONSE_WORDS, measured, symptom_assessed, without_words
from app.services.counted_items import REPEATED, UNKNOWN_KIND, CountedItem, present_quotes
from app.services.drug_names import GENERIC_DRUG_WORDS

__all__ = [
    "CONVENTION_OFF",
    "GENERIC",
    "MANAGED_ELSEWHERE",
    "MULTIPLE_MORBIDITIES",
    "NOT_INTENSIVE",
    "NOT_LISTED",
    "NO_ASSESSMENT",
    "NO_PLAN",
    "assessment_evaluates",
    "counted_problems_level",
    "morbidity_reason",
    "problem_items",
    "unlisted_diagnoses",
    "with_morbidity",
]

LOW = ASSESSED_ONLY_CEILING
NO_ASSESSMENT = "no_assessment"
NO_PLAN = "no_plan"
GENERIC = "generic_plan"
MANAGED_ELSEWHERE = "managed_elsewhere"
MULTIPLE_MORBIDITIES = "multiple_morbidities_intensive"
NOT_INTENSIVE = "not_intensive"
CONVENTION_OFF = "convention_off"
NOT_IN_POOL = frozenset({NO_ASSESSMENT, REPEATED, NOT_INTENSIVE, CONVENTION_OFF})
MIN_INTENSIVE_CONDITIONS = 3
SERIOUS = MDM_LEVELS[2]
INTENSIVE_ACTION = re.compile(
    r"\b(start\w*|initiat\w*|add|added|stop\w*|discontinu\w*|hold|held|increas\w*|decreas\w*|adjust\w*|titrat\w*|"
    r"taper\w*|switch\w*|order\w*|stat|iv|intravenous|transfus\w*|transfer\w*|admit\w*|hospital\w*|telemetry|"
    r"closely|q ?\d+ ?h|every \d+ hours?)\b"
)
NOT_LISTED = "not_listed"
DIAGNOSIS_KIND = "diagnosis"
SUPPORTED = "supported"
MET = "met"
STEM_LENGTH = 6
MIN_CONDITION_WORD = 4
CONDITION_FILLER = frozenset(
    {
        "acute",
        "associated",
        "bilateral",
        "chronic",
        "classified",
        "complicated",
        "complication",
        "complications",
        "condition",
        "current",
        "disease",
        "disorder",
        "elsewhere",
        "encounter",
        "episode",
        "essential",
        "family",
        "history",
        "initial",
        "left",
        "long",
        "mild",
        "moderate",
        "other",
        "personal",
        "primary",
        "recurrent",
        "right",
        "secondary",
        "sequela",
        "severe",
        "single",
        "site",
        "specified",
        "stage",
        "status",
        "subsequent",
        "syndrome",
        "term",
        "type",
        "uncomplicated",
        "unspecified",
        "with",
        "without",
    }
)
GENERIC_PLAN_WORD = re.compile(
    r"a|above|after|all|also|an|as|back|be|below|by|care|change|changes|clinic|closely|continue|continued|"
    r"continuing|current|currently|day|days|directed|discussed|dose|doses|follow|followup|for|home|in|it|listed|"
    r"manage|management|med|meds|monitor|monitored|monitoring|month|months|needed|next|no|now|observe|of|office|"
    r"on|one|or|order|ordered|orders|outlined|patient|per|plan|plans|prescribed|present|previously|prn|pt|recheck|"
    r"regimen|return|reviewed|routine|rtc|same|see|six|supportive|the|then|this|three|time|to|today|treatment|two|"
    r"up|visit|week|weeks|will|with|year"
)
STATUS_WORDS = frozenset(
    {"stable", "chronic", "controlled", "unchanged", "improved", "improving", "resolved", "baseline", "at", "is", "and"}
)
STATUS_ASSESSED = re.compile(
    r"\b(stable|unstable|unchanged|progress\w*|exacerbat\w*|flare\w*|compensated|decompensated|remission|"
    r"relaps\w*|symptomatic|well|poorly|optimal|suboptimal|labile|elevated)\b"
)
ACTION_TAKEN = re.compile(
    r"\b(start\w*|begin|began|initiat\w*|add|added|adding|stop\w*|discontinu\w*|hold|held|increas\w*|decreas\w*|"
    r"adjust\w*|titrat\w*|taper\w*|switch\w*|order\w*|check\w*|recheck\w*|repeat\w*|obtain\w*|refer\w*|"
    r"consult\w*|schedul\w*|educat\w*|counsel\w*|discuss\w*|prescrib\w*|biops\w*|imaging|ultrasound|x ray|xray|"
    r"ct|mri|ekg|ecg|labs?|cultures?|debrid\w*)\b"
)
MANAGED_BY_OTHER = re.compile(
    r"\b(followed|managed|treated|handled|seen) by\b|\bunder the care of\b|\bdefer\w* to\b|"
    r"\bper (?:his |her |their |the )?(?:\w+ologist|\w+ology|specialist|nephro\w*|cardio\w*|onco\w*|psych\w*|"
    r"neuro\w*|pcp|primary care)\b"
)


def problem_items(problems: Sequence[ProblemEvidence]) -> list[CountedItem]:
    return _distinct([_problem(item) for item in problems])


def morbidity_reason(items: Sequence[CountedItem], problems: Sequence[ProblemEvidence], *, counted: bool) -> str:
    if not counted:
        return CONVENTION_OFF
    serious = [
        problem
        for item, problem in zip(items, problems, strict=True)
        if _serious(item) and INTENSIVE_ACTION.search(folded_text(problem.plan_quote))
    ]
    return "" if len(serious) >= MIN_INTENSIVE_CONDITIONS else NOT_INTENSIVE


def with_morbidity(items: Sequence[CountedItem], reason: str) -> list[CountedItem]:
    return [_morbidity(item, reason) for item in items]


def counted_problems_level(items: Sequence[CountedItem]) -> str | None:
    known = [item for item in items if item.kind in PROBLEM_CATEGORIES and item.why not in NOT_IN_POOL]
    addressed = [item.kind for item in known if item.counted]
    assessed_only = [item.kind for item in known if not item.counted]
    return problems_level(addressed, assessed_only)


def assessment_evaluates(quote: str, name: str) -> bool:
    text = without_words(folded_text(quote), folded_text(name).split())
    if RESPONSE_WORDS.search(text) or STATUS_ASSESSED.search(text) or ACTION_TAKEN.search(text):
        return True
    return measured(text) or symptom_assessed(text)


def unlisted_diagnoses(diagnoses: Sequence[DiagnosisFinding], em: EmReview) -> list[CountedItem]:
    texts = [f"{item.name} {item.assessment_quote} {item.plan_quote}" for item in em.problems]
    texts += [f"{item.item} {item.quote}" for item in em.unverified if item.element == "problems"]
    stems = {stem for text in texts for stem in _condition_stems(text)}
    assessed = [folded_text(item.assessment_quote) for item in em.problems if item.assessment_quote.strip()]
    found: dict[str, CountedItem] = {}
    for diagnosis in diagnoses:
        key = folded_text(diagnosis.name)
        if diagnosis.status != SUPPORTED or not key or key in found:
            continue
        if _condition_stems(diagnosis.name) & stems or _shares_quote(diagnosis, assessed):
            continue
        found[key] = CountedItem(
            "problems", DIAGNOSIS_KIND, diagnosis.name, _met_quotes(diagnosis), None, False, NOT_LISTED
        )
    return list(found.values())


def _problem(item: ProblemEvidence) -> CountedItem:
    quotes = present_quotes(item.assessment_quote, item.plan_quote)
    if item.category not in PROBLEM_CATEGORIES:
        return CountedItem("problems", item.category, item.name, quotes, None, False, UNKNOWN_KIND)
    level = PROBLEM_LEVELS[item.category]
    if not item.assessment_quote.strip():
        return CountedItem("problems", item.category, item.name, quotes, None, False, NO_ASSESSMENT)
    if item.plan_quote.strip() and not _generic_plan(item):
        return CountedItem("problems", item.category, item.name, quotes, level, True)
    why = _not_addressed(item)
    if not why:
        return CountedItem("problems", item.category, item.name, quotes, level, True)
    capped = level if level_rank(level) <= level_rank(LOW) else LOW
    return CountedItem("problems", item.category, item.name, quotes, capped, False, why)


def _serious(item: CountedItem) -> bool:
    if not item.counted or item.kind == MULTIPLE_MORBIDITIES or item.level is None:
        return False
    return level_rank(item.level) >= level_rank(SERIOUS)


def _morbidity(item: CountedItem, reason: str) -> CountedItem:
    if item.kind != MULTIPLE_MORBIDITIES or not item.counted or not reason:
        return item
    return replace(item, level=None, counted=False, why=reason)


def _not_addressed(item: ProblemEvidence) -> str:
    if MANAGED_BY_OTHER.search(folded_text(item.assessment_quote)):
        return MANAGED_ELSEWHERE
    if assessment_evaluates(item.assessment_quote, item.name):
        return ""
    return GENERIC if item.plan_quote.strip() else NO_PLAN


def _generic_plan(item: ProblemEvidence) -> bool:
    words = set(folded_text(item.plan_quote).split()) - set(folded_text(item.name).split()) - STATUS_WORDS
    return all(word in GENERIC_DRUG_WORDS or GENERIC_PLAN_WORD.fullmatch(word) or word.isdigit() for word in words)


def _distinct(items: list[CountedItem]) -> list[CountedItem]:
    best: dict[str, CountedItem] = {}
    for item in items:
        key = folded_text(item.label)
        if key and (key not in best or _weight(item) > _weight(best[key])):
            best[key] = item
    return [
        item
        if best.get(folded_text(item.label), item) is item
        else replace(item, level=None, counted=False, why=REPEATED)
        for item in items
    ]


def _weight(item: CountedItem) -> tuple[bool, int]:
    return item.counted, level_rank(item.level) if item.level else -1


def _condition_stems(text: str) -> set[str]:
    words = folded_text(text).split()
    return {
        word[:STEM_LENGTH]
        for word in words
        if word.isalpha() and len(word) >= MIN_CONDITION_WORD and word not in CONDITION_FILLER
    }


def _shares_quote(diagnosis: DiagnosisFinding, assessed: list[str]) -> bool:
    quotes = [folded_text(quote) for quote in (*diagnosis.evidence, *_met_quotes(diagnosis)) if quote.strip()]
    return any(quote in other or other in quote for quote in quotes for other in assessed if quote and other)


def _met_quotes(diagnosis: DiagnosisFinding) -> tuple[str, ...]:
    if diagnosis.meat_elements is None:
        return ()
    elements = diagnosis.meat_elements.by_name().values()
    return tuple(dict.fromkeys(item.quote for item in elements if item.state == MET and item.quote.strip()))
