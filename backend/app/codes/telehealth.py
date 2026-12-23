from __future__ import annotations

from datetime import date

from app.codes.em import MDM_LEVELS, code_by_mdm, code_by_time, em_position, higher_em

__all__ = ["OFFICE_FAMILIES", "SETTING_FAMILIES", "setting_family_code"]

OFFICE_FAMILIES = frozenset({"office_new", "office_established"})
SETTING_FAMILIES = frozenset(
    {
        "nursing_initial",
        "nursing_subsequent",
        "nursing_discharge",
        "inpatient_initial",
        "inpatient_subsequent",
        "inpatient_same_day",
        "inpatient_discharge",
        "home_new",
        "home_established",
    }
)


def setting_family_code(
    billed: str | None,
    supported: str | None,
    *,
    mdm: str | None,
    minutes: int | None,
    by_time: bool,
    service_date: date | None = None,
) -> str | None:
    billed_at = em_position(billed) if billed else None
    supported_at = em_position(supported) if supported else None
    if billed_at is None or supported_at is None:
        return None
    family = billed_at[0]
    if family.id not in SETTING_FAMILIES or supported_at[0].id not in OFFICE_FAMILIES:
        return None
    timed = code_by_time(family, minutes, service_date=service_date) if by_time and minutes is not None else None
    return higher_em(timed, code_by_mdm(family, mdm) if mdm in MDM_LEVELS else None)
