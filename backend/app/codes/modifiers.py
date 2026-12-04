from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from types import MappingProxyType

from app.codes.em import EM_FAMILIES, codes_of_families, is_em_code

__all__ = [
    "ACO_COMPLEXITY_MODIFIER",
    "ATTENDING_HOSPICE_MODIFIER",
    "COMPLEXITY_MODIFIER",
    "MODIFIERS_FROM",
    "MODIFIER_CODES",
    "PREVENTIVE_MODIFIER",
    "PRINCIPAL_PHYSICIAN_MODIFIER",
    "PROCEDURE_MODIFIERS",
    "SPLIT_SHARED_MODIFIER",
    "TELEHEALTH_INCIDENT_TO_MODIFIER",
    "TELEHEALTH_PLATFORM_MODIFIER",
    "UNRELATED_HOSPICE_MODIFIER",
    "VISIT_MODIFIERS",
    "allowed_modifiers",
    "modifier_meaning",
]

PRINCIPAL_PHYSICIAN_MODIFIER = "AI"
SPLIT_SHARED_MODIFIER = "FS"
PREVENTIVE_MODIFIER = "33"
ATTENDING_HOSPICE_MODIFIER = "GV"
UNRELATED_HOSPICE_MODIFIER = "GW"
COMPLEXITY_MODIFIER = "B1"
ACO_COMPLEXITY_MODIFIER = "B2"
TELEHEALTH_PLATFORM_MODIFIER = "BB"
TELEHEALTH_INCIDENT_TO_MODIFIER = "BC"
MEDICARE_2027 = date(2027, 1, 1)
ADVANCE_CARE_PLANNING = frozenset({"99497", "99498"})
HOSPICE_MEANINGS = {
    ATTENDING_HOSPICE_MODIFIER: "Hospice patient's attending physician, not employed or paid by the hospice",
    UNRELATED_HOSPICE_MODIFIER: "Service not related to the hospice patient's terminal condition",
}
TELEHEALTH_2027_MEANINGS = {
    TELEHEALTH_PLATFORM_MODIFIER: "Telehealth through a contracted third-party virtual platform (from 2027)",
    TELEHEALTH_INCIDENT_TO_MODIFIER: "Telehealth furnished incident to a practitioner's service (from 2027)",
}

VISIT_MODIFIERS: Mapping[str, str] = MappingProxyType(
    {
        "24": "Unrelated E/M during a postoperative period",
        "25": "Separately identifiable E/M on the same day",
        "57": "Decision for surgery",
        "93": "Audio-only telehealth",
        "95": "Audio-video telehealth",
        PRINCIPAL_PHYSICIAN_MODIFIER: "Principal physician of record, on an initial nursing facility or hospital visit",
        SPLIT_SHARED_MODIFIER: "Split or shared visit, in a hospital, emergency department or skilled nursing facility",
        **HOSPICE_MEANINGS,
        COMPLEXITY_MODIFIER: "Visit complexity of an office or home visit, Medicare from 2027 (replaces G2211)",
        ACO_COMPLEXITY_MODIFIER: "Visit complexity of an office or home visit by an ACO participant, Medicare 2027",
        **TELEHEALTH_2027_MEANINGS,
    }
)

PROCEDURE_MODIFIERS: Mapping[str, str] = MappingProxyType(
    {
        "26": "Professional component",
        PREVENTIVE_MODIFIER: "Preventive service: advance care planning furnished with the annual wellness visit",
        "50": "Bilateral procedure",
        "59": "Distinct procedural service",
        "76": "Repeat procedure by the same physician",
        "77": "Repeat procedure by another physician",
        "91": "Repeat clinical laboratory test",
        **HOSPICE_MEANINGS,
        "LT": "Left side",
        "RT": "Right side",
        "XE": "Separate encounter",
        "XP": "Separate practitioner",
        "XS": "Separate structure",
        "XU": "Unusual non-overlapping service",
        **TELEHEALTH_2027_MEANINGS,
    }
)


MODIFIER_CODES: Mapping[str, frozenset[str]] = MappingProxyType(
    {
        PRINCIPAL_PHYSICIAN_MODIFIER: codes_of_families("nursing_initial", "inpatient_initial"),
        SPLIT_SHARED_MODIFIER: codes_of_families(
            *(family.id for family in EM_FAMILIES if family.id.startswith(("inpatient", "nursing"))),
            "emergency",
            "critical_care",
        ),
        COMPLEXITY_MODIFIER: codes_of_families("office_new", "office_established", "home_new", "home_established"),
        ACO_COMPLEXITY_MODIFIER: codes_of_families("office_new", "office_established", "home_new", "home_established"),
        PREVENTIVE_MODIFIER: ADVANCE_CARE_PLANNING,
    }
)
MODIFIERS_FROM: Mapping[str, date] = MappingProxyType(
    dict.fromkeys(
        (COMPLEXITY_MODIFIER, ACO_COMPLEXITY_MODIFIER, TELEHEALTH_PLATFORM_MODIFIER, TELEHEALTH_INCIDENT_TO_MODIFIER),
        MEDICARE_2027,
    )
)


def allowed_modifiers(code: str) -> Mapping[str, str]:
    key = code.strip().upper()
    listed = VISIT_MODIFIERS if is_em_code(key) else PROCEDURE_MODIFIERS
    return MappingProxyType(
        {modifier: meaning for modifier, meaning in listed.items() if key in MODIFIER_CODES.get(modifier, {key})}
    )


def modifier_meaning(code: str, modifier: str, *, service_date: date | None = None) -> str | None:
    key = modifier.strip().upper()
    starts = MODIFIERS_FROM.get(key)
    if starts is not None and (service_date is None or service_date < starts):
        return None
    return allowed_modifiers(code).get(key)
