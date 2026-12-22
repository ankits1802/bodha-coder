from __future__ import annotations

import json
from collections.abc import Iterable

from app.codes.billing_codes import Code
from app.core.errors import Conflict
from app.core.security import digest
from app.models import Note

__all__ = ["CLAIM_CHANGED", "READING_CHANGED", "claim_version", "refuse_changed_claim", "refuse_other_reading"]

CLAIM_CHANGED = "this claim changed after you opened it; check it again before you approve"
READING_CHANGED = "this note was read again or its codes were edited after you opened it; check it again"


def claim_version(note: Note, codes: Iterable[Code]) -> str:
    lines = [[code.type, code.code, list(code.modifiers), code.units] for code in codes]
    return digest(json.dumps([note.current_analysis_id, lines]))


def refuse_changed_claim(note: Note, codes: Iterable[Code], seen: str | None) -> None:
    if seen is not None and seen != claim_version(note, codes):
        raise Conflict(CLAIM_CHANGED)


def refuse_other_reading(note: Note, analysis_id: str | None) -> None:
    if analysis_id is not None and analysis_id != note.current_analysis_id:
        raise Conflict(READING_CHANGED)
