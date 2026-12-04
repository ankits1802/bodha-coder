from __future__ import annotations

from collections.abc import Iterable
from datetime import date

from app.codes.billing_codes import Code
from app.codes.em import codes_of_families, is_em_code
from app.codes.nursing_stays import NURSING_INITIAL_VISITS, EarlierVisit
from app.codes.payer_rules import PayerFlag, code_labels
from app.codes.places import NURSING_FACILITY_PLACES

__all__ = ["HOSPITAL_DISCHARGES", "SEPARATE_SAME_DAY", "same_day_flags"]

HOSPITAL_DISCHARGES = codes_of_families("inpatient_discharge")
SEPARATE_SAME_DAY = codes_of_families("critical_care")


def same_day_flags(
    codes: Iterable[Code],
    place_code: str,
    service_date: date,
    history: Iterable[EarlierVisit],
    *,
    provider: str | None,
    specialty: str | None,
) -> list[PayerFlag]:
    visits = tuple(code for code in codes if _counted(code.code) and code.type == "CPT")
    admitted = place_code in NURSING_FACILITY_PLACES and any(code.code in NURSING_INITIAL_VISITS for code in visits)
    discharged = any(code.code in HOSPITAL_DISCHARGES for code in visits)
    others = tuple(
        visit
        for visit in history
        if visit.service_date == service_date
        and _counted(visit.code)
        and not _paid_together(visit, admitted, discharged)
    )
    if not visits or not others:
        return []
    admissions = tuple(visit for visit in others if _admission_conflict(visit, provider, admitted))
    if admissions:
        return [PayerFlag("admission_same_day", "denial", code_labels(visits), others=_codes(admissions))]
    group = tuple(visit for visit in others if _same_group(visit, provider, specialty))
    return [PayerFlag("visit_same_day", "risk", code_labels(visits), others=_codes(group))] if group else []


def _counted(code: str) -> bool:
    return is_em_code(code) and code not in SEPARATE_SAME_DAY


def _admits(visit: EarlierVisit) -> bool:
    return visit.place_code in NURSING_FACILITY_PLACES and visit.code in NURSING_INITIAL_VISITS


def _admission_conflict(visit: EarlierVisit, provider: str | None, admitted: bool) -> bool:
    same_provider = provider is not None and visit.provider == provider
    return same_provider and admitted != _admits(visit)


def _paid_together(visit: EarlierVisit, admitted: bool, discharged: bool) -> bool:
    return (admitted and visit.code in HOSPITAL_DISCHARGES) or (discharged and _admits(visit))


def _same_group(other: EarlierVisit, provider: str | None, specialty: str | None) -> bool:
    if provider is not None and other.provider == provider:
        return True
    return (
        bool(specialty and other.specialty) and specialty.strip().casefold() == str(other.specialty).strip().casefold()
    )


def _codes(visits: tuple[EarlierVisit, ...]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(visit.code for visit in visits))
