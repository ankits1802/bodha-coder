from __future__ import annotations

from typing import Any

from app.ai.contracts import PracticeRules
from app.models import Practice

__all__ = ["CODING_RULES", "DOCUMENTATION_RULES", "practice_rules", "rules_record"]

CODING_RULES = "coding_rules"
DOCUMENTATION_RULES = "documentation_rules"
DOCUMENTATION_FIELDS = ("signature_policy", "time_documentation", "medical_necessity")
MAX_RULE_CHARACTERS = 2000


def practice_rules(practice: Practice) -> PracticeRules | None:
    setup = practice.setup or {}
    coding = setup.get(CODING_RULES) or {}
    documentation = setup.get(DOCUMENTATION_RULES) or {}
    rules = PracticeRules(
        common_codes=_text(coding.get("common_codes")),
        modifier_rules=_text(coding.get("modifier_rules")),
        coding_preferences=_text(coding.get("coding_preferences")),
        documentation=tuple(
            (field, text) for field in DOCUMENTATION_FIELDS if (text := _text(documentation.get(field)))
        ),
    )
    return rules if _has_any(rules) else None


def rules_record(rules: PracticeRules | None) -> dict[str, Any] | None:
    if rules is None:
        return None
    return {
        "common_codes": rules.common_codes,
        "listed_codes": sorted(rules.listed_codes),
        "modifier_rules": rules.modifier_rules,
        "coding_preferences": rules.coding_preferences,
        "documentation": dict(rules.documentation),
    }


def _text(value: Any) -> str:
    return " ".join(str(value or "").split())[:MAX_RULE_CHARACTERS]


def _has_any(rules: PracticeRules) -> bool:
    return bool(rules.common_codes or rules.modifier_rules or rules.coding_preferences or rules.documentation)
