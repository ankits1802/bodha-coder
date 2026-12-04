from __future__ import annotations

from app.ai.contracts import EmReview
from app.codes.billing_codes import Code
from app.codes.em import describe_em, is_em_code, level_of
from app.codes.places import TELEHEALTH_PLACES
from app.codes.telehealth import setting_family_code

__all__ = ["TIME_BASIS", "telehealth_visit"]

TIME_BASIS = "Time"


def telehealth_visit(em: EmReview, billed: tuple[Code, ...], place_code: str | None) -> EmReview:
    if place_code not in TELEHEALTH_PLACES:
        return em
    billed_em = next((code.code for code in billed if code.type == "CPT" and is_em_code(code.code)), None)
    answered = level_of(em.code)
    mdm = answered.mdm if answered else None
    kept = setting_family_code(billed_em, em.code, mdm=mdm, minutes=em.time_minutes, by_time=em.basis == TIME_BASIS)
    if kept is None:
        return em
    family = (describe_em(kept) or kept).split(" · ")[0].lower()
    reason = (
        f"Telehealth keeps the family of the patient's setting: {billed_em} was billed, so the visit is coded as "
        f"{family}, not as an office visit."
    )
    changes = {"code": kept, "alternative_code": None, "alternative_reason": None}
    return em.model_copy(update={**changes, "justification": f"{reason} {em.justification}".strip()})
