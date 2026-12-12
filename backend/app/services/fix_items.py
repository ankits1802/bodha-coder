from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from app.services.finding import Finding
from app.services.written_questions import plain_for_provider, written_key

__all__ = [
    "FINDING",
    "FIX_GROUPS",
    "MEAT_PREFIX",
    "MISSING",
    "NECESSITY",
    "NECESSITY_KEY",
    "REQUIRED_PREFIX",
    "SPECIFICITY",
    "FixItem",
    "fix_items",
]

FINDING = "finding"
SPECIFICITY = "specificity"
NECESSITY = "necessity"
MISSING = "missing"
FIX_GROUPS = (FINDING, SPECIFICITY, NECESSITY, MISSING)
NECESSITY_KEY = "necessity"
MEAT_PREFIX = "meat:"
REQUIRED_PREFIX = "required:"
MEDICAL_NECESSITY = "medical necessity"
UNSUPPORTED = "unsupported"
SUSPECTED_PREFIX = "hcc:"
NECESSITY_TEXT = "Please document the reason for this visit and the clinical need for the care you provided."
MEAT_TEXT = "Please document whether {name} was monitored, evaluated, assessed or treated at this visit, and how."
GAP_TEXT = "Please document any further detail you can confirm about “{quote}”."
GAP_PLAIN = "Please document any further detail you can confirm about the diagnoses in this note."
REQUIRED_TEXT = "Not found in the note: {element}."


@dataclass(frozen=True)
class FixItem:
    key: str
    group: str
    text: str
    finding_key: str | None

    @property
    def written_key(self) -> str:
        return written_key(self.text)


def fix_items(findings: Sequence[Finding], audit: Mapping[str, Any] | None) -> list[FixItem]:
    items = [
        *_titled(findings, "audit_finding", FINDING),
        *_gaps(findings),
        *_necessity(findings),
        *_meat(findings),
        *_required(audit),
    ]
    return _unique(item for item in items if plain_for_provider(item.text))


def _titled(findings: Sequence[Finding], kind: str, group: str) -> list[FixItem]:
    return [FixItem(item.key, group, " ".join(item.title.split()), item.key) for item in findings if item.kind == kind]


def _gaps(findings: Sequence[Finding]) -> list[FixItem]:
    return [FixItem(item.key, SPECIFICITY, _gap_text(item), item.key) for item in findings if item.kind == "cdi_gap"]


def _gap_text(gap: Finding) -> str:
    quote = next((" ".join(quote.split()) for quote in gap.evidence if quote.strip()), "")
    worded = GAP_TEXT.format(quote=quote.rstrip(".")) if quote else ""
    return worded if plain_for_provider(worded) else GAP_PLAIN


def _necessity(findings: Sequence[Finding]) -> list[FixItem]:
    risk = next(
        (item for item in findings if item.kind == "audit_risk" and MEDICAL_NECESSITY in item.title.casefold()), None
    )
    return [FixItem(NECESSITY_KEY, NECESSITY, NECESSITY_TEXT, risk.key)] if risk else []


def _meat(findings: Sequence[Finding]) -> list[FixItem]:
    return [
        FixItem(f"{MEAT_PREFIX}{item.key}", NECESSITY, MEAT_TEXT.format(name=" ".join(item.title.split())), item.key)
        for item in findings
        if item.kind == "diagnosis"
        and not item.key.startswith(SUSPECTED_PREFIX)
        and item.detail.get("status") == UNSUPPORTED
    ]


def _required(audit: Mapping[str, Any] | None) -> list[FixItem]:
    rows = (audit or {}).get("requiredElements") or []
    missing = [
        " ".join(str(row.get("element") or "").split())
        for row in rows
        if isinstance(row, Mapping) and not row.get("present")
    ]
    return [
        FixItem(f"{REQUIRED_PREFIX}{element}", MISSING, REQUIRED_TEXT.format(element=element), None)
        for element in missing
        if element
    ]


def _unique(items: Iterable[FixItem]) -> list[FixItem]:
    seen: set[str] = set()
    kept: list[FixItem] = []
    for item in items:
        if item.written_key in seen:
            continue
        seen.add(item.written_key)
        kept.append(item)
    return kept
