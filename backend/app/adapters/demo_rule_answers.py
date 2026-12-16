from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from typing import Any

from app.ai.prompts.rule_questions import RULES_HEADING
from app.ai.rule_questions import ANSWERS, NOT_APPLICABLE

__all__ = ["RULE_CHECK_PARTS", "demo_rule_checks", "demo_rule_questions", "with_rule_answers"]

RULE_CHECK_PARTS = ("ruleChecks",)
MAX_QUOTE = 200


def with_rule_answers(bundle: dict[str, Any], parts: Sequence[str], prompt: str, note: str) -> dict[str, Any]:
    if tuple(parts) == RULE_CHECK_PARTS:
        return {"ruleChecks": demo_rule_checks(prompt, note)}
    audit = bundle.get("audit")
    if isinstance(audit, dict) and RULES_HEADING in prompt:
        audit["ruleChecks"] = demo_rule_checks(prompt, note)
    return bundle


def demo_rule_questions(prompt: str) -> list[dict[str, Any]]:
    heading = prompt.rfind(RULES_HEADING)
    start = prompt.find("[", heading) if heading >= 0 else -1
    if start < 0:
        return []
    try:
        found, _ = json.JSONDecoder().raw_decode(prompt, start)
    except json.JSONDecodeError:
        return []
    return [item for item in found if isinstance(item, dict)] if isinstance(found, list) else []


def demo_rule_checks(prompt: str, note: str) -> list[dict[str, str]]:
    quote = _first_line(note)
    return [_answer(item, note, quote) for item in demo_rule_questions(prompt)]


def _answer(item: dict[str, Any], note: str, quote: str) -> dict[str, str]:
    question = str(item.get("question", ""))
    digest = hashlib.sha256(f"{question}\n{note}".encode()).digest()
    answer = ANSWERS[digest[0] % len(ANSWERS)]
    return {"ruleId": str(item.get("ruleId", "")), "answer": answer, "quote": "" if answer == NOT_APPLICABLE else quote}


def _first_line(note: str) -> str:
    return next((line.strip()[:MAX_QUOTE] for line in note.splitlines() if line.strip()), "")
