from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.services.query_options import NOT_APPLICABLE
from app.services.written_questions import is_written_key

__all__ = ["answer_options"]


def answer_options(question: Mapping[str, Any]) -> list[str]:
    options = [str(option) for option in question.get("options") or []]
    if is_written_key(str(question.get("key") or "")) and NOT_APPLICABLE not in options:
        return [*options, NOT_APPLICABLE]
    return options
