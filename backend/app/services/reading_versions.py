from __future__ import annotations

from app.ai.review import PROMPT_VERSION
from app.models import Analysis

__all__ = ["is_outdated", "version_parts"]


def version_parts(version: str | None) -> tuple[int, ...] | None:
    parts = (version or "").strip().split(".")
    if not all(part.isdigit() for part in parts):
        return None
    return tuple(int(part) for part in parts)


def is_outdated(analysis: Analysis | None, *, live: str = PROMPT_VERSION) -> bool:
    if analysis is None or analysis.report is None:
        return False
    read_with, current = version_parts(analysis.prompt_version), version_parts(live)
    return read_with is not None and current is not None and read_with < current
