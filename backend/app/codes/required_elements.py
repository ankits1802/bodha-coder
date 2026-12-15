from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

__all__ = [
    "ELEMENT_NOTE_KINDS",
    "REQUIRED_ELEMENTS",
    "ElementCheck",
    "element_check",
    "element_key",
    "element_name",
]

SOAP, HP, PROGRESS, DAP = "SOAP Note", "H&P Note", "Progress Note", "DAP Note"
TELEHEALTH_INITIAL, TELEHEALTH_FOLLOW_UP = "Telehealth Initial Note", "Telehealth Follow-up Note"
CARE_PLANNING, FACILITY_DISCHARGE = "Advance Care Planning", "Nursing Facility Discharge Summary"
WOUND_CARE, DISCHARGE = "Wound Care Note", "Discharge Note"
VISIT_NOTES = (SOAP, HP, PROGRESS, TELEHEALTH_INITIAL, TELEHEALTH_FOLLOW_UP)
REQUIRED_ELEMENTS: dict[str, tuple[str, ...]] = {
    "chief_complaint": ("chief complaint",),
    "history_of_present_illness": ("history of present illness", "detailed history of present illness", "hpi"),
    "interval_history": ("interval history",),
    "review_of_systems": ("review of systems", "ros"),
    "vital_signs": ("vital signs", "vitals"),
    "physical_examination": ("physical examination", "physical exam", "examination", "exam"),
    "assessment": ("assessment",),
    "plan": ("plan", "admission orders or plan"),
    "medications": ("medications", "medication"),
    "allergies": ("allergies",),
    "follow_up": ("follow up",),
    "signature": ("signature", "provider signature", "practitioner signature", "physician signature"),
}
ELEMENT_NOTE_KINDS: dict[str, tuple[str, ...]] = {
    "chief_complaint": VISIT_NOTES,
    "history_of_present_illness": (SOAP, HP, TELEHEALTH_INITIAL),
    "interval_history": (PROGRESS, TELEHEALTH_FOLLOW_UP),
    "review_of_systems": VISIT_NOTES,
    "vital_signs": (SOAP, HP),
    "physical_examination": (SOAP, HP, PROGRESS),
    "assessment": (*VISIT_NOTES, DAP, WOUND_CARE),
    "plan": (*VISIT_NOTES, DAP, WOUND_CARE),
    "medications": (SOAP, HP, TELEHEALTH_INITIAL),
    "allergies": (HP, TELEHEALTH_INITIAL),
    "follow_up": (SOAP, FACILITY_DISCHARGE, DISCHARGE),
    "signature": (CARE_PLANNING, FACILITY_DISCHARGE),
}
ASIDES = re.compile(r"\([^)]*\)")
SEPARATORS = re.compile(r"[^a-z0-9]+")


@dataclass(frozen=True)
class ElementCheck:
    checked: frozenset[str]
    absent: frozenset[str]


def element_name(text: str) -> str:
    return SEPARATORS.sub(" ", ASIDES.sub(" ", text.lower())).strip()


def element_key(text: str) -> str | None:
    name = element_name(text)
    for key, heads in REQUIRED_ELEMENTS.items():
        if any(name == head or name.startswith(f"{head} ") for head in heads):
            return key
    return None


def element_check(required: Sequence[Any]) -> ElementCheck:
    checked: set[str] = set()
    absent: set[str] = set()
    for row in required:
        if not isinstance(row, Mapping) or not isinstance(row.get("present"), bool):
            continue
        key = element_key(str(row.get("element") or ""))
        if key is None:
            continue
        checked.add(key)
        if row["present"] is False:
            absent.add(key)
    return ElementCheck(frozenset(checked), frozenset(absent))
