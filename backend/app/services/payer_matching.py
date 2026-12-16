from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from app.ai.file_fields import FileFieldsAnswer
from app.models import Practice
from app.services.payers import payer_list
from app.services.upload_matching import CHECK_BELOW, MODEL_ONLY, NOTHING, Matched

__all__ = ["LISTED_PAYER", "PayerRef", "confident_payer", "payer_of", "payer_refs"]

LISTED_PAYER = 0.9


@dataclass(frozen=True)
class PayerRef:
    id: str
    name: str
    plan_type: str


def payer_refs(practice: Practice) -> list[PayerRef]:
    return [
        PayerRef(payer["id"], payer["name"], payer.get("plan_type") or "")
        for payer in payer_list(practice)
        if payer.get("active")
    ]


def payer_of(answer: FileFieldsAnswer | None, payers: Sequence[PayerRef]) -> Matched[str]:
    if answer is None:
        return NOTHING
    found = answer.payer
    listed = next((payer for payer in payers if payer.id == found.id.strip()), None)
    if listed is None:
        return NOTHING
    return Matched(listed.id, LISTED_PAYER if found.quoted else MODEL_ONLY)


def confident_payer(match: Matched[str]) -> str | None:
    return match.value if match.confidence >= CHECK_BELOW else None
