from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from typing import Any

from app.codes.em import MDM_LEVELS, is_em_code
from app.services.finding import VISIT_KIND, Finding

__all__ = [
    "ALIGNED",
    "VisitLevelFacts",
    "aligned_audit",
    "aligned_findings",
    "level_advice",
    "level_line",
    "plain_words",
    "visit_level_facts",
]

PLAIN_WORDS = (
    (re.compile(r"\b(?:up|over)-?coding\b", re.I), "billing higher"),
    (re.compile(r"\b(?:up|over)-?coded\b", re.I), "billed higher"),
    (re.compile(r"\b(?:up|over)-?codes?\b", re.I), "bill higher"),
    (re.compile(r"\b(?:down|under)-?coding\b", re.I), "billing lower"),
    (re.compile(r"\b(?:down|under)-?coded\b", re.I), "billed lower"),
    (re.compile(r"\b(?:down|under)-?codes?\b", re.I), "bill lower"),
)
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
EM_CODE = re.compile(r"\b9\d{4}\b")
MDM_WORDS = re.compile(r"\b(?:mdm|medical decision[- ]making|decision[- ]making|complexity)\b", re.I)
LEVEL_WORDS = re.compile(r"\b(straightforward|low|moderate|high)\b", re.I)
LEVEL_NUMBER = re.compile(r"\blevel[- ]?(?:[1-5]|i{1,3}v?|v)\b(?![.,]?\d)", re.I)
LEVEL_TOPIC = re.compile(
    r"\b(?:e/?m|evaluation and management|visit level|visit code|level of service|level billed|billed level|"
    r"mdm|medical decision[- ]making|decision[- ]making|complexity)\b",
    re.I,
)
LEVEL_ABOVE = re.compile(r"\b(?:above (?:the )?documentation|level above|higher level)\b", re.I)
HIGHER_CLAIM = re.compile(
    r"\b(?:billing higher|billed higher|bill higher|exceeds?|exceeding|too high|not supported|unsupported|"
    r"above what|above (?:the )?documentation|level above|higher level)\b",
    re.I,
)
LOWER_CLAIM = re.compile(r"\b(?:billing lower|billed lower|bill lower|too low|below what|supports? a higher)\b", re.I)
LEVEL_CLAIM = re.compile(r"\b(?:billing|billed|bill) (?:higher|lower)\b", re.I)
LEVEL_CHECK = re.compile(r"\b(?:e/?m|evaluation and management|visit level|level of service|mdm|decision)", re.I)
CHECK_STATUS = {"keep": "Pass", "lower": "Fail"}
UNSURE_STATUS = "Warning"
LEVEL_TITLE = "Visit level"
TIME_BASIS = "Time"
ALIGNED = "aligned"
AUDIT_KINDS = frozenset({"audit_risk", "audit_finding"})
TEXT_FIELDS = {
    "codingCompliance": ("finding",),
    "cmsCDICompliance": ("note",),
    "requiredElements": ("deficiency",),
    "riskAreas": ("risk", "recommendation", "suggestedText"),
    "findings": ("title", "detail", "suggestedText"),
}
FINDING_FIELDS = {"audit_risk": ("risk", "recommendation"), "audit_finding": ("title", "detail")}
SHORT_FIELDS = frozenset({"risk"})
ADVICE_FIELDS = frozenset({"finding", "note", "deficiency", "detail"})


@dataclass(frozen=True)
class VisitLevelFacts:
    action: str
    billed: str | None
    supported: str | None
    mdm: str | None
    recommendation: str | None = None
    basis: str | None = None


UNCONFIRMED = VisitLevelFacts("review", None, None, None)


def visit_level_facts(visit: Finding | None) -> VisitLevelFacts:
    if visit is None or visit.kind != VISIT_KIND:
        return UNCONFIRMED
    if visit.action == "review":
        return VisitLevelFacts(visit.action, visit.code_before, None, None)
    mdm = visit.detail.get("mdm_level")
    shown = mdm if mdm in MDM_LEVELS else None
    advice = visit.detail.get("recommendation")
    basis = visit.detail.get("basis")
    return VisitLevelFacts(visit.action, visit.code_before, visit.code_after, shown, advice or None, basis)


def aligned_audit(audit: dict[str, Any] | None, visit: Finding | None) -> dict[str, Any] | None:
    if not audit:
        return audit
    facts = visit_level_facts(visit)
    aligned = {key: _aligned_items(audit.get(key), fields, facts) for key, fields in TEXT_FIELDS.items()}
    aligned["codingCompliance"] = [_level_check(item, facts) for item in aligned["codingCompliance"] or []]
    shown = {key: value for key, value in aligned.items() if audit.get(key) is not None}
    summary = audit.get("auditSummary")
    if summary:
        shown["auditSummary"] = _aligned(summary, facts, fallback=level_line(facts))
    return {**audit, **shown}


def aligned_findings(findings: Sequence[Finding]) -> list[Finding]:
    visit = next((item for item in findings if item.kind == VISIT_KIND), None)
    facts = visit_level_facts(visit)
    return [_aligned_finding(item, facts) for item in findings]


def level_line(facts: VisitLevelFacts) -> str:
    if facts.supported is None:
        return "Could not confirm: Bodha could not confirm the visit level from the note."
    shown = _supported_words(facts)
    if facts.action == "keep":
        return f"Level correct: the note supports the billed {shown}."
    if facts.action == "lower":
        return f"Billed higher: the note supports {shown}, below the billed {facts.billed}."
    if facts.action == "raise":
        return f"Billed lower: the note supports {shown}, above the billed {facts.billed}."
    if facts.action == "replace":
        return f"The note supports {shown}, a different family of visit codes from the billed {facts.billed}."
    return f"The note supports {shown}."


def level_advice(facts: VisitLevelFacts) -> str:
    if facts.action == "lower" and facts.recommendation:
        return f"Billed higher: {facts.billed} is billed. {facts.recommendation}"
    return level_line(facts)


def plain_words(text: str) -> str:
    for pattern, words in PLAIN_WORDS:
        text = pattern.sub(lambda found, words=words: _cased(found.group(0), words), text)
    return text


def _supported_words(facts: VisitLevelFacts) -> str:
    if facts.basis == TIME_BASIS:
        return f"{facts.supported} (by total time)"
    return f"{facts.supported} ({facts.mdm} decision making)" if facts.mdm else str(facts.supported)


def _aligned_finding(finding: Finding, facts: VisitLevelFacts) -> Finding:
    if finding.kind not in AUDIT_KINDS or finding.detail.get(ALIGNED):
        return finding
    title_field, text_field = FINDING_FIELDS[finding.kind]
    title = _aligned(finding.title, facts, fallback=_fallback(title_field, facts)) if finding.title else ""
    text = _aligned(finding.reasoning, facts, fallback=_fallback(text_field, facts)) if finding.reasoning else ""
    return replace(finding, title=title, reasoning=text)


def _aligned_items(items: Any, fields: Iterable[str], facts: VisitLevelFacts) -> list[dict[str, Any]] | None:
    if items is None:
        return None
    return [_aligned_item(item, fields, facts) for item in items]


def _aligned_item(item: dict[str, Any], fields: Iterable[str], facts: VisitLevelFacts) -> dict[str, Any]:
    changed = {
        name: _aligned(item[name], facts, fallback=_fallback(name, facts))
        for name in fields
        if isinstance(item.get(name), str) and item[name]
    }
    return {**item, **changed}


def _fallback(field: str, facts: VisitLevelFacts) -> str:
    if field == "title":
        return LEVEL_TITLE
    if field in SHORT_FIELDS:
        return level_line(facts)
    return level_advice(facts) if field in ADVICE_FIELDS else ""


def _level_check(item: dict[str, Any], facts: VisitLevelFacts) -> dict[str, Any]:
    if not LEVEL_CHECK.search(str(item.get("check") or "")):
        return item
    return {**item, "status": CHECK_STATUS.get(facts.action, UNSURE_STATUS), "finding": level_advice(facts)}


def _aligned(text: str, facts: VisitLevelFacts, *, fallback: str) -> str:
    kept = [sentence for sentence in SENTENCE_END.split(plain_words(text)) if not _contradicts(sentence, facts)]
    return " ".join(kept) if kept else fallback


def _contradicts(sentence: str, facts: VisitLevelFacts) -> bool:
    codes = {code for code in EM_CODE.findall(sentence) if is_em_code(code)}
    levels = {word.capitalize() for word in LEVEL_WORDS.findall(sentence)} if MDM_WORDS.search(sentence) else set()
    numbered = LEVEL_NUMBER.search(sentence) is not None
    claimed = LEVEL_CLAIM.search(sentence) or LEVEL_ABOVE.search(sentence)
    if not (codes or levels or numbered or claimed or LEVEL_TOPIC.search(sentence)):
        return False
    if numbered:
        return True
    if facts.supported is None:
        return bool(codes or levels or HIGHER_CLAIM.search(sentence) or LOWER_CLAIM.search(sentence))
    if codes and (facts.supported not in codes or codes - {facts.supported, facts.billed}):
        return True
    if levels and facts.mdm not in levels:
        return True
    return _wrong_direction(sentence, facts.action)


def _wrong_direction(sentence: str, action: str) -> bool:
    if HIGHER_CLAIM.search(sentence) and action != "lower":
        return True
    return bool(LOWER_CLAIM.search(sentence)) and action != "raise"


def _cased(found: str, words: str) -> str:
    return words[0].upper() + words[1:] if found[:1].isupper() else words
