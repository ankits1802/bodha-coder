from __future__ import annotations

from collections.abc import Mapping
from typing import Any

__all__ = [
    "DEFAULT_OPTIONS",
    "NOT_AGREED",
    "NOT_APPLICABLE",
    "OTHER_ANSWER",
    "SUSPECTED",
    "SUSPECTED_OPTIONS",
    "UNDETERMINED",
    "offered_options",
]

OTHER_ANSWER = "Other"
NOT_APPLICABLE = "Doesn't apply"
UNDETERMINED = "Clinically undetermined"
RULED_OUT = "Ruled out"
DEFAULT_OPTIONS = ("Yes", "No", UNDETERMINED)
SUSPECTED_OPTIONS = ("Confirmed", RULED_OUT, UNDETERMINED)
SUSPECTED = "suspected"
NOT_AGREED = frozenset(("No", RULED_OUT, UNDETERMINED, OTHER_ANSWER, NOT_APPLICABLE))


def offered_options(detail: Mapping[str, Any]) -> list[str]:
    named = [str(option) for option in detail.get("options") or [] if str(option) != OTHER_ANSWER]
    if not named:
        named = list(SUSPECTED_OPTIONS if detail.get("status") == SUSPECTED else DEFAULT_OPTIONS)
    if UNDETERMINED not in named and detail.get("status") == SUSPECTED:
        named.append(UNDETERMINED)
    return [*named, OTHER_ANSWER]
