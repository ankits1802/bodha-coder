from __future__ import annotations

from dataclasses import dataclass
from typing import Any

__all__ = ["REPEATED", "UNKNOWN_KIND", "CountedItem", "present_quotes"]

UNKNOWN_KIND = "unknown_kind"
REPEATED = "counted_once"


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


def present_quotes(*quotes: str) -> tuple[str, ...]:
    return tuple(quote for quote in quotes if quote.strip())
