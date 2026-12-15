from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from app.core.security import digest
from app.services.finding import Finding
from app.services.written_questions import plain_for_provider, written_key

__all__ = [
    "FINDING",
    "FINDING_LEAD",
    "FIX_GROUPS",
    "FIX_CHOICE_WORDS",
    "FIX_ORDER",
    "FIX_PREFIX",
    "GAP_LEAD",
    "MEAT_PREFIX",
    "MISSING",
    "NECESSITY",
    "NECESSITY_KEY",
    "NOTES",
    "QUESTIONS",
    "REQUIRED_PREFIX",
    "SPECIFICITY",
    "FixItem",
    "FixListing",
    "asked_words",
    "fix_identity",
    "fix_listing",
    "fix_rank",
    "fix_section",
    "fix_subject",
    "fix_items",
    "question_detail",
    "question_listing",
]

MISSING = "missing"
NECESSITY = "necessity"
SPECIFICITY = "specificity"
FINDING = "finding"
NOTES = "notes"
QUESTIONS = "questions"
FIX_ORDER = (MISSING, NECESSITY, SPECIFICITY, FINDING, NOTES, QUESTIONS)
FIX_GROUPS = (MISSING, NECESSITY, SPECIFICITY, FINDING)
FIX_PREFIX = "fix:"
FIX_CHOICE_WORDS = {"skip": "Left out of the provider request", "ask": "Put back in the provider request"}
NECESSITY_SUBJECT = "Medical necessity"
IDENTITY_LENGTH = 80
IDENTITY_DIGITS = 16
NECESSITY_KEY = "necessity"
MEAT_PREFIX = "meat:"
REQUIRED_PREFIX = "required:"
MEDICAL_NECESSITY = "medical necessity"
UNSUPPORTED = "unsupported"
SUSPECTED_PREFIX = "hcc:"
NECESSITY_TEXT = "Please document the reason for this visit and the clinical need for the care you provided."
NECESSITY_TOPIC = "Reason for the visit"
MEAT_TEXT = "Please document whether {name} was monitored, evaluated, assessed or treated at this visit, and how."
GAP_TEXT = "Please document any further detail you can confirm about “{topic}”."
GAP_LEAD = "Please document any further detail you can confirm about these diagnoses:"
GAP_PLAIN = "Please document any further detail you can confirm about the diagnoses in this note."
GAP_TOPIC = "Diagnosis detail"
FINDING_TEXT = "Please review and document, if it applies to this visit: {topic}."
FINDING_LEAD = "Please review and document, if they apply to this visit:"
LISTED_WORDING = {SPECIFICITY: (GAP_TEXT, GAP_LEAD), FINDING: (FINDING_TEXT, FINDING_LEAD)}
REQUIRED_TEXT = "Please document the {element} if it applies to this visit."
EARLIER_REQUIRED_TEXT = "Not found in the note: {element}."


@dataclass(frozen=True)
class FixListing:
    lead: str
    label: str


@dataclass(frozen=True)
class FixItem:
    key: str
    group: str
    text: str
    finding_key: str | None
    topic: str
    earlier_text: str | None = None
    detail: str | None = None

    @property
    def written_key(self) -> str:
        return written_key(self.text)

    @property
    def identity(self) -> str:
        return fix_identity(self.key)

    @property
    def asked_keys(self) -> tuple[str, ...]:
        earlier = (written_key(self.earlier_text),) if self.earlier_text else ()
        return (self.identity, self.written_key, *earlier)

    @property
    def listing(self) -> FixListing | None:
        return fix_listing(self.group, self.text, self.topic)

    @property
    def provider_detail(self) -> str | None:
        return _plain_words(self.detail)


def fix_section(group: object) -> str:
    return next((section for section in FIX_GROUPS if section == group), QUESTIONS)


def fix_rank(section: str) -> int:
    return FIX_ORDER.index(section)


def fix_identity(key: str) -> str:
    whole = f"{FIX_PREFIX}{key}"
    if len(whole) <= IDENTITY_LENGTH:
        return whole
    return f"{whole[: IDENTITY_LENGTH - IDENTITY_DIGITS - 1]}~{digest(key)[:IDENTITY_DIGITS]}"


def fix_listing(group: object, text: object, topic: object) -> FixListing | None:
    wording = LISTED_WORDING.get(str(group))
    label = _spaced(topic)
    if wording is None or not label:
        return None
    template, lead = wording
    return FixListing(lead, label) if _spaced(text) == template.format(topic=label) else None


def question_listing(question: Mapping[str, Any]) -> FixListing | None:
    return fix_listing(question.get("fix_group"), question.get("text"), question.get("topic"))


def question_detail(question: Mapping[str, Any]) -> str | None:
    return _plain_words(question.get("detail"))


def asked_words(question: Mapping[str, Any]) -> str:
    return " ".join(part for part in (_spaced(question.get("text")), question_detail(question)) if part)


def fix_subject(identity: str, titles: Mapping[str, str]) -> str | None:
    if not identity.startswith(FIX_PREFIX):
        return None
    key = identity.removeprefix(FIX_PREFIX)
    if key.startswith(REQUIRED_PREFIX):
        return key.removeprefix(REQUIRED_PREFIX)
    if key == NECESSITY_KEY:
        return NECESSITY_SUBJECT
    finding_key = key.removeprefix(MEAT_PREFIX)
    return titles.get(finding_key, finding_key)


def fix_items(findings: Sequence[Finding], audit: Mapping[str, Any] | None) -> list[FixItem]:
    items = [
        *_titled(findings, "audit_finding", FINDING),
        *_gaps(findings),
        *_necessity(findings, audit),
        *_meat(findings),
        *_required(audit),
    ]
    kept = _unique(item for item in items if plain_for_provider(item.text))
    return sorted(kept, key=lambda item: (fix_rank(item.group), item.listing is None))


def _titled(findings: Sequence[Finding], kind: str, group: str) -> list[FixItem]:
    return [_finding_item(item, group) for item in findings if item.kind == kind]


def _finding_item(finding: Finding, group: str) -> FixItem:
    earlier = " ".join(finding.title.split())
    title = earlier.rstrip(".")
    return FixItem(finding.key, group, FINDING_TEXT.format(topic=title), finding.key, title, earlier)


def _gaps(findings: Sequence[Finding]) -> list[FixItem]:
    return [_gap_item(item) for item in findings if item.kind == "cdi_gap"]


def _gap_item(gap: Finding) -> FixItem:
    quote = next((" ".join(quote.split()).rstrip(".") for quote in gap.evidence if quote.strip()), "")
    worded = GAP_TEXT.format(topic=quote) if quote else ""
    if plain_for_provider(worded):
        return FixItem(gap.key, SPECIFICITY, worded, gap.key, quote)
    return FixItem(gap.key, SPECIFICITY, GAP_PLAIN, gap.key, GAP_TOPIC)


def _necessity(findings: Sequence[Finding], audit: Mapping[str, Any] | None) -> list[FixItem]:
    risk = next(
        (item for item in findings if item.kind == "audit_risk" and MEDICAL_NECESSITY in item.title.casefold()), None
    )
    if risk is None:
        return []
    detail = _necessity_note(audit) or _spaced(risk.reasoning) or None
    return [FixItem(NECESSITY_KEY, NECESSITY, NECESSITY_TEXT, risk.key, NECESSITY_TOPIC, detail=detail)]


def _necessity_note(audit: Mapping[str, Any] | None) -> str:
    rows = (audit or {}).get("cmsCDICompliance") or []
    standard = next(
        (
            row
            for row in rows
            if isinstance(row, Mapping) and MEDICAL_NECESSITY in str(row.get("standard") or "").casefold()
        ),
        None,
    )
    return _spaced(standard.get("note")) if standard else ""


def _meat(findings: Sequence[Finding]) -> list[FixItem]:
    return [_meat_item(item) for item in findings if _unsupported_diagnosis(item)]


def _unsupported_diagnosis(finding: Finding) -> bool:
    billed = finding.kind == "diagnosis" and not finding.key.startswith(SUSPECTED_PREFIX)
    return billed and finding.detail.get("status") == UNSUPPORTED


def _meat_item(finding: Finding) -> FixItem:
    name = " ".join(finding.title.split())
    return FixItem(f"{MEAT_PREFIX}{finding.key}", NECESSITY, MEAT_TEXT.format(name=name), finding.key, name)


def _required(audit: Mapping[str, Any] | None) -> list[FixItem]:
    rows = (audit or {}).get("requiredElements") or []
    missing = [
        " ".join(str(row.get("element") or "").split())
        for row in rows
        if isinstance(row, Mapping) and not row.get("present")
    ]
    return [_required_item(element) for element in missing if element]


def _required_item(element: str) -> FixItem:
    named = element.rstrip(".")
    lowered = named[:1].lower() + named[1:] if named[1:2].islower() else named
    return FixItem(
        f"{REQUIRED_PREFIX}{element}",
        MISSING,
        REQUIRED_TEXT.format(element=lowered),
        None,
        named,
        EARLIER_REQUIRED_TEXT.format(element=element),
    )


def _unique(items: Iterable[FixItem]) -> list[FixItem]:
    seen: set[str] = set()
    kept: list[FixItem] = []
    for item in items:
        if item.written_key in seen:
            continue
        seen.add(item.written_key)
        kept.append(item)
    return kept


def _plain_words(value: object) -> str | None:
    words = _spaced(value)
    return words if words and plain_for_provider(words) else None


def _spaced(value: object) -> str:
    return " ".join(str(value or "").split())
