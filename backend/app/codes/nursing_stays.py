from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from types import MappingProxyType

from app.codes.billing_codes import Code
from app.codes.em import codes_of_families
from app.codes.payer_rules import PayerFlag, code_labels
from app.codes.places import NURSING_FACILITY_PLACES, TELEHEALTH_PLACES

__all__ = [
    "HOSPITAL_STAY_VISITS",
    "NURSING_DISCHARGES",
    "NURSING_INITIAL_VISITS",
    "STAY_PLACES",
    "STAY_VISIT_GAP_DAYS",
    "SUBSEQUENT_BY_INITIAL",
    "EarlierVisit",
    "initial_nursing_visits",
    "repeated_initial_visit",
    "same_specialty",
    "subsequent_for_initial",
]

NURSING_INITIAL_VISITS = codes_of_families("nursing_initial")
NURSING_DISCHARGES = codes_of_families("nursing_discharge")
NURSING_VISITS = codes_of_families("nursing_initial", "nursing_subsequent", "nursing_discharge")
HOSPITAL_STAY_VISITS = codes_of_families(
    "inpatient_initial", "inpatient_subsequent", "inpatient_same_day", "inpatient_discharge"
)
STAY_VISIT_GAP_DAYS = 60 + 10
STAY_PLACES = NURSING_FACILITY_PLACES | TELEHEALTH_PLACES
SUBSEQUENT_BY_INITIAL = MappingProxyType({"99304": "99308", "99305": "99309", "99306": "99310"})
LOWEST_INITIAL = "99304"
STRAIGHTFORWARD = "Straightforward"
STRAIGHTFORWARD_SUBSEQUENT = "99307"


@dataclass(frozen=True, slots=True)
class EarlierVisit:
    service_date: date
    place_code: str
    code: str
    specialty: str | None = None
    provider: str | None = None


def initial_nursing_visits(codes: Iterable[Code], place_code: str) -> tuple[Code, ...]:
    if place_code not in STAY_PLACES:
        return ()
    return tuple(code for code in codes if code.type == "CPT" and code.code in NURSING_INITIAL_VISITS)


def subsequent_for_initial(code: str, mdm: str | None = None) -> str | None:
    if code == LOWEST_INITIAL and mdm == STRAIGHTFORWARD:
        return STRAIGHTFORWARD_SUBSEQUENT
    return SUBSEQUENT_BY_INITIAL.get(code)


def repeated_initial_visit(
    codes: Iterable[Code],
    place_code: str,
    service_date: date,
    history: Iterable[EarlierVisit],
    *,
    specialty: str | None = None,
    mdm: str | None = None,
) -> PayerFlag | None:
    initial = initial_nursing_visits(codes, place_code)
    visits = tuple(history)
    opened = _stay_opened(visits, service_date, specialty)
    if not initial or opened is None or _stay_ended(visits, opened, service_date):
        return None
    suggested = subsequent_for_initial(initial[0].code, mdm)
    return PayerFlag("initial_visit_repeated", "risk", code_labels(initial), opened, suggested)


def same_specialty(first: str | None, second: str | None) -> bool:
    if not first or not second:
        return True
    return first.strip().casefold() == second.strip().casefold()


def _stay_opened(visits: tuple[EarlierVisit, ...], before: date, specialty: str | None) -> date | None:
    starts = [visit.service_date for visit in visits if _opened_stay(visit, before, specialty)]
    return max(starts) if starts else None


def _opened_stay(visit: EarlierVisit, before: date, specialty: str | None) -> bool:
    initial = visit.code in NURSING_INITIAL_VISITS and visit.place_code in STAY_PLACES
    return initial and visit.service_date < before and same_specialty(visit.specialty, specialty)


def _stay_ended(visits: tuple[EarlierVisit, ...], opened: date, service_date: date) -> bool:
    between = [visit for visit in visits if opened <= visit.service_date <= service_date]
    if any(visit.code in NURSING_DISCHARGES for visit in between):
        return True
    if any(visit.code in HOSPITAL_STAY_VISITS and visit.service_date > opened for visit in between):
        return True
    seen = [
        visit.service_date
        for visit in between
        if visit.code in NURSING_VISITS and visit.place_code in STAY_PLACES and visit.service_date < service_date
    ]
    return (service_date - max(seen, default=opened)).days > STAY_VISIT_GAP_DAYS
