from __future__ import annotations

from dataclasses import replace

from app.ai.contracts import PERSON_SOURCE, SETTING_SOURCE, EmReview
from app.codes.billing_codes import Code
from app.codes.em import describe_em, visit_type_family_code, visit_type_of
from app.services.finding import Encounter, Finding
from app.services.telehealth_visits import TIME_BASIS
from app.services.visit_level import billed_visit

__all__ = ["binding_visit_type", "visit_type_reason", "visit_type_visit", "with_visit_type_reason"]


def binding_visit_type(encounter: Encounter | None, billed: tuple[Code, ...]) -> str | None:
    if encounter is None or encounter.visit_type is None:
        return None
    if encounter.visit_type_source == PERSON_SOURCE:
        return encounter.visit_type
    billed_em = billed_visit(billed)
    agrees = billed_em is not None and visit_type_of(billed_em) == encounter.visit_type
    return encounter.visit_type if encounter.visit_type_source == SETTING_SOURCE and agrees else None


def visit_type_visit(em: EmReview, billed: tuple[Code, ...], encounter: Encounter | None) -> EmReview:
    visit_type = binding_visit_type(encounter, billed)
    if visit_type is None or encounter is None:
        return em
    by_time = em.basis == TIME_BASIS
    kept = visit_type_family_code(
        em.code, visit_type, minutes=em.time_minutes, by_time=by_time, service_date=encounter.service_date
    )
    if kept is None:
        return em
    changes = {"code": kept, "alternative_code": None, "alternative_reason": None}
    return em.model_copy(update={**changes, "justification": f"{visit_type_reason(kept)} {em.justification}".strip()})


def visit_type_reason(kept: str) -> str:
    family = (describe_em(kept) or kept).split(" · ")[0].lower()
    return f"The note's visit type is {visit_type_of(kept)}, so the visit is coded as {family}."


def with_visit_type_reason(visit: Finding, answered: EmReview, coded: EmReview) -> Finding:
    if coded.code == answered.code:
        return visit
    return replace(visit, reasoning=f"{visit_type_reason(coded.code)} {visit.reasoning}".strip())
