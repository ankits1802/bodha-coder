from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

__all__ = ["MAX_OFFERED_CODES", "MAX_REQUEST_CHARACTERS", "DraftRequest", "draft_request"]

MAX_REQUEST_CHARACTERS = 2000
MAX_OFFERED_CODES = 40


@dataclass(frozen=True)
class DraftRequest:
    text: str
    codes: tuple[str, ...]
    left_out: tuple[str, ...] = ()


def draft_request(text: str, project_codes: Sequence[str] | None) -> DraftRequest:
    words = " ".join(text.split())
    kept, rest = words[:MAX_REQUEST_CHARACTERS], words[MAX_REQUEST_CHARACTERS:]
    return DraftRequest(kept, tuple(dict.fromkeys(project_codes or ())), (rest,) if rest else ())
