from __future__ import annotations

from app.ai.contracts import CodeOpportunity, CodeReview, ReviewInputs
from app.codes.billing_codes import is_known_cpt
from app.codes.em import is_em_code

__all__ = ["listed_opportunities"]


def listed_opportunities(review: CodeReview, inputs: ReviewInputs) -> CodeReview:
    listed = inputs.practice_rules.listed_codes if inputs.practice_rules else frozenset()
    billed = {code.code.upper() for code in inputs.billed_codes}
    kept: dict[str, CodeOpportunity] = {}
    for item in review.opportunities:
        code = item.code.strip().upper()
        if _worth_showing(code, item, listed, billed):
            kept.setdefault(code, item.model_copy(update={"code": code}))
    return review.model_copy(update={"opportunities": list(kept.values())})


def _worth_showing(code: str, item: CodeOpportunity, listed: frozenset[str], billed: set[str]) -> bool:
    if code not in listed or code in billed or is_em_code(code) or not is_known_cpt(code):
        return False
    return any(quote.strip() for quote in item.evidence)
