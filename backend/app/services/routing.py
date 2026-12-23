from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace

from app.codes.billing_codes import MAX_MODIFIERS, MIN_UNITS, Code, line_key
from app.codes.em import is_em_code, levels_too_high
from app.codes.payer_rules import SEPARATE_VISIT_MODIFIER
from app.models.review_rounds import BILLED_HIGHER, BILLED_LOWER, LEVEL_CORRECT
from app.services.finding import (
    CODE_CHANGE_ACTIONS,
    IF_KEPT,
    SEVERE_AUDIT,
    UNREAD_LEVEL_TITLE,
    VISIT_KIND,
    VISIT_PROPOSALS,
    WITH_RAISE,
    Finding,
    is_level_unread,
    is_pattern_risk,
    is_procedure,
)

__all__ = [
    "ACCEPTING_CHOICES",
    "CHANGE_KINDS",
    "COMPLIANCE_LEVEL_GAP",
    "QUESTION_KINDS",
    "RETURNED_LANE_REASON",
    "SAME_VISIT_LANE_REASON",
    "Placement",
    "choices_for",
    "claim",
    "critical_risks",
    "has_diagnosis_codes",
    "is_sampleable",
    "level_group",
    "level_too_high",
    "levels_above",
    "open_questions",
    "place",
    "without_provider",
]

COMPLIANCE_LEVEL_GAP = 2
LOWERING_ACTIONS = ("lower", "replace")
QUESTION_KINDS = ("cdi_query", "diagnosis")
CHANGE_KINDS = (VISIT_KIND, "diagnosis", "code_review", "modifier")
REPLACING_KINDS = (VISIT_KIND, "diagnosis", "code_review")
ACCEPTING_CHOICES = ("accept", "add")
INFO_ACTION = "info"
RETURNED_LANE_REASON = "returned"
SAME_VISIT_LANE_REASON = "same_visit"
LEVEL_GROUP_OF = {"keep": LEVEL_CORRECT, "raise": BILLED_LOWER, "lower": BILLED_HIGHER, "replace": BILLED_HIGHER}
ADDED_HEADLINES = (
    (VISIT_KIND, "Visit code missing"),
    ("diagnosis", "Diagnosis missing"),
    ("modifier", "Modifier missing"),
    ("code_review", "Add-on code missing"),
)


@dataclass(frozen=True)
class Placement:
    lane: str
    reason: str
    headline: str


RETURNED_PLACEMENT = Placement("coder", RETURNED_LANE_REASON, "Returned")
PROVIDER_LANE = "provider"
MATCHES_PLACEMENT = Placement("approve", "matches", "Matches the note")
SAME_VISIT_PLACEMENT = Placement("coder", SAME_VISIT_LANE_REASON, "Same visit as another note")


def choices_for(findings: Iterable[Finding], decisions: Mapping[str, str]) -> dict[str, str]:
    return {finding.key: decisions.get(finding.key, finding.default_choice) for finding in findings}


def open_questions(findings: Iterable[Finding], choices: Mapping[str, str]) -> list[Finding]:
    return [
        item for item in findings if item.kind in QUESTION_KINDS and item.action == "ask" and choices[item.key] == "ask"
    ]


def has_diagnosis_codes(codes: Iterable[Code]) -> bool:
    return any(code.type == "ICD-10" for code in codes)


def place(
    findings: list[Finding],
    *,
    flagged: bool,
    cleared: bool,
    awaiting_provider: bool,
    billed_diagnoses: bool,
    returned: bool = False,
    same_visit: bool = False,
    uploaded_gap: int = 0,
) -> Placement:
    em = next((item for item in findings if item.kind == VISIT_KIND), None)
    gap = max(levels_above(em.code_before, em) if em and em.code_before else 0, uploaded_gap)
    too_high = level_too_high(findings) is not None or uploaded_gap >= COMPLIANCE_LEVEL_GAP
    automatic = bool(critical_risks(findings)) or too_high
    if flagged or (automatic and not cleared):
        return _compliance_placement(flagged, gap)
    if awaiting_provider:
        return Placement("provider", "waiting_on_provider", "Waiting on provider")
    if same_visit:
        return SAME_VISIT_PLACEMENT
    if returned:
        return RETURNED_PLACEMENT
    changes = [item for item in findings if _needs_coder(item, billed_diagnoses=billed_diagnoses)]
    if changes:
        return Placement("coder", "code_changes", _change_headline(em, changes))
    questions = open_questions(findings, choices_for(findings, {}))
    if questions:
        count = len(questions)
        return Placement("provider", "questions", f"{count} question{'s' if count > 1 else ''} to send")
    if any(_is_diagnosis_add(item) for item in findings):
        return Placement("approve", "matches", "Diagnoses added from the note")
    return MATCHES_PLACEMENT


def critical_risks(findings: Iterable[Finding]) -> list[Finding]:
    return [item for item in findings if item.kind == "audit_risk" and item.severity in SEVERE_AUDIT]


def level_too_high(findings: Iterable[Finding]) -> Finding | None:
    visit = next((item for item in findings if item.kind == VISIT_KIND), None)
    if visit is None or visit.action not in LOWERING_ACTIONS or not visit.code_before:
        return None
    return visit if levels_above(visit.code_before, visit) >= COMPLIANCE_LEVEL_GAP else None


def levels_above(uploaded: str, visit: Finding) -> int:
    if visit.detail.get("pays_more"):
        return 0
    return levels_too_high(uploaded, visit.detail.get("raise_target") or visit.code_after)


def without_provider(placement: Placement) -> Placement:
    return MATCHES_PLACEMENT if placement.lane == PROVIDER_LANE else placement


def level_group(findings: Iterable[Finding]) -> str | None:
    em = next((item for item in findings if item.kind == VISIT_KIND), None)
    if em is None:
        return None
    if em.action == "add" or (em.action == "replace" and em.detail.get("pays_more")):
        return BILLED_LOWER
    return LEVEL_GROUP_OF.get(em.action)


def is_sampleable(findings: list[Finding], placement: Placement, *, billed_diagnoses: bool) -> bool:
    if any(is_pattern_risk(item) for item in findings):
        return False
    group = level_group(findings)
    if group == LEVEL_CORRECT:
        return placement.lane == "approve" and placement.reason == "matches"
    visit = next((item for item in findings if item.kind == VISIT_KIND), None)
    if group != BILLED_LOWER or visit is None or visit.action != "raise":
        return False
    if placement.lane != "coder" or placement.reason != "code_changes":
        return False
    changes = [item for item in findings if _needs_coder(item, billed_diagnoses=billed_diagnoses)]
    if any(item.kind != VISIT_KIND for item in changes):
        return False
    return not open_questions(findings, choices_for(findings, {}))


def _needs_coder(item: Finding, *, billed_diagnoses: bool) -> bool:
    if item.action not in CODE_CHANGE_ACTIONS or item.kind not in CHANGE_KINDS:
        return False
    return billed_diagnoses or not _is_diagnosis_add(item)


def _is_diagnosis_add(item: Finding) -> bool:
    return item.kind == "diagnosis" and item.action == "add"


def _compliance_placement(flagged: bool, gap: int) -> Placement:
    if flagged:
        return Placement("compliance", "flagged", "Flagged for compliance")
    if gap >= COMPLIANCE_LEVEL_GAP:
        return Placement("compliance", "levels_too_high", f"{gap} levels too high")
    return Placement("compliance", "audit_risk", "Critical audit risk")


def _change_headline(em: Finding | None, changes: list[Finding]) -> str:
    if em is not None and is_level_unread(em):
        return UNREAD_LEVEL_TITLE
    if em is not None and em.action == "lower":
        return "Billed too high"
    if em is not None and em.action == "raise":
        return "Billed too low"
    if em is not None and em.action == "replace":
        return "Wrong visit code family"
    added = {item.kind for item in changes if item.action == "add"}
    headline = next((text for kind, text in ADDED_HEADLINES if kind in added), None)
    return headline or f"{len(changes)} code change{'s' if len(changes) > 1 else ''}"


def claim(billed: tuple[Code, ...], findings: list[Finding], choices: Mapping[str, str]) -> tuple[Code, ...]:
    changed = _visit_choice(findings, choices, accepted=True)
    kept_as_billed = _visit_choice(findings, choices, accepted=False)
    findings = [_for_visit(item, changed=changed, kept=kept_as_billed) for item in findings]
    accepted = [
        item
        for item in findings
        if choices[item.key] in ACCEPTING_CHOICES and (changed or WITH_RAISE not in item.detail)
    ]
    by_before = {
        item.code_before: item
        for item in findings
        if item.code_before and item.kind in REPLACING_KINDS and item.action != INFO_ACTION
    }
    kept = _billed_lines(billed, by_before, choices)
    em = next(
        (item for item in accepted if item.kind == VISIT_KIND and item.code_before is None and item.code_after), None
    )
    if em is not None and choices[em.key] == "accept" and not any(_is_visit(code) for code in kept):
        kept.insert(0, _added_visit(em.code_after or "", kept))
    codes = _unique(kept + [code for item in accepted if (code := _added_code(item)) is not None])
    for item in accepted:
        if item.kind == "modifier" and item.action == "add":
            codes = _with_modifier(codes, item)
    return tuple(codes)


def _billed_lines(billed: tuple[Code, ...], by_before: Mapping[str, Finding], choices: Mapping[str, str]) -> list[Code]:
    kept: list[Code] = []
    counted: set[str] = set()
    for code in billed:
        item = by_before.get(code.code)
        if code.code in counted:
            continue
        choice = choices[item.key] if item else "keep"
        kept += _apply(code, item, choice)
        if item is not None and choice in ACCEPTING_CHOICES and _corrects_units(item):
            counted.add(code.code)
    return kept


def _corrects_units(item: Finding) -> bool:
    return item.action == "replace" and item.code_after == item.code_before and "units" in item.detail


def _is_visit(code: Code) -> bool:
    return code.type == "CPT" and is_em_code(code.code)


def _added_visit(code: str, kept: list[Code]) -> Code:
    return Code(code, "CPT", (SEPARATE_VISIT_MODIFIER,) if any(is_procedure(item) for item in kept) else ())


def _apply(code: Code, item: Finding | None, choice: str) -> list[Code]:
    if item is None or choice not in ACCEPTING_CHOICES:
        return [code]
    if item.action == "remove":
        return []
    if item.code_after and item.action in ("lower", "raise", "replace"):
        return [replace(code, code=item.code_after, units=int(item.detail.get("units", code.units)))]
    return [code]


def _added_code(item: Finding) -> Code | None:
    if item.action != "add" or item.code_before is not None or not item.code_after:
        return None
    if item.kind == "diagnosis":
        return Code(item.code_after, "ICD-10")
    if item.kind == "code_review":
        return Code(item.code_after, "CPT", units=int(item.detail.get("units", MIN_UNITS)))
    return None


def _with_modifier(codes: list[Code], item: Finding) -> list[Code]:
    modifier = str(item.detail.get("modifier") or "")
    on_visit = bool(item.detail.get("on_visit"))
    for index, code in enumerate(codes):
        matches = is_em_code(code.code) if on_visit else code.code == item.code_before
        if code.type != "CPT" or not matches:
            continue
        if modifier and modifier not in code.modifiers and len(code.modifiers) < MAX_MODIFIERS:
            codes = [*codes[:index], replace(code, modifiers=(*code.modifiers, modifier)), *codes[index + 1 :]]
        return codes
    return codes


def _visit_choice(findings: list[Finding], choices: Mapping[str, str], *, accepted: bool) -> bool:
    actions = VISIT_PROPOSALS if accepted else ("lower", *VISIT_PROPOSALS)
    return any(
        item.kind == VISIT_KIND and item.action in actions and (choices[item.key] in ACCEPTING_CHOICES) is accepted
        for item in findings
    )


def _for_visit(item: Finding, *, changed: bool, kept: bool) -> Finding:
    if changed and item.action == "remove" and WITH_RAISE in item.detail:
        return replace(item, action="replace", code_after=item.code_before)
    if not kept or IF_KEPT not in item.detail:
        return item
    units = int(item.detail[IF_KEPT])
    if item.action == "add":
        action = "add" if units else INFO_ACTION
        return replace(item, action=action, detail={**item.detail, "units": units})
    if units == 0:
        return replace(item, action="remove", code_after=None)
    return replace(item, action="replace", code_after=item.code_before, detail={**item.detail, "units": units})


def _unique(codes: list[Code]) -> list[Code]:
    lines: dict[tuple[str, str, tuple[str, ...]], Code] = {}
    for code in sorted(codes, key=lambda item: item.type != "CPT"):
        lines.setdefault(line_key(code), code)
    return list(lines.values())
