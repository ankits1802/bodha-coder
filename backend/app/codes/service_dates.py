from __future__ import annotations

from datetime import date

from app.codes.em import VISIT_RULES_FROM, visit_rules_gap
from app.codes.icd import code_set_gap, served_from

__all__ = ["first_readable_date", "service_date_gap"]


def service_date_gap(service_date: date) -> str | None:
    return visit_rules_gap(service_date) or code_set_gap(service_date)


def first_readable_date() -> date:
    return max(VISIT_RULES_FROM, served_from())
