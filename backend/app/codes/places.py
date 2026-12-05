from __future__ import annotations

from typing import Literal

__all__ = [
    "HOME_PLACES",
    "INPATIENT_PLACE",
    "NURSING_FACILITY_PLACE",
    "NURSING_FACILITY_PLACES",
    "SETTING_BY_PLACE",
    "SKILLED_NURSING_PLACE",
    "TELEHEALTH_PLACES",
    "Setting",
    "UnknownPlaceOfService",
    "setting_for",
]

Setting = Literal["office", "nursing_facility", "inpatient", "emergency", "home", "telehealth"]

TELEHEALTH_PLACES = frozenset({"02", "10"})
INPATIENT_PLACE = "21"
SKILLED_NURSING_PLACE = "31"
NURSING_FACILITY_PLACE = "32"
NURSING_FACILITY_PLACES = frozenset({SKILLED_NURSING_PLACE, NURSING_FACILITY_PLACE, "54", "56"})
HOME_PLACES = frozenset({"12", "13", "14", "33", "55"})

SETTING_BY_PLACE: dict[str, Setting] = {
    "02": "telehealth",
    "10": "telehealth",
    "11": "office",
    "12": "home",
    "13": "home",
    "14": "home",
    "19": "office",
    "21": "inpatient",
    "22": "office",
    "23": "emergency",
    "31": "nursing_facility",
    "32": "nursing_facility",
    "33": "home",
    "54": "nursing_facility",
    "55": "home",
    "56": "nursing_facility",
}


class UnknownPlaceOfService(LookupError):
    pass


def setting_for(place_code: str) -> Setting:
    if place_code not in SETTING_BY_PLACE:
        raise UnknownPlaceOfService(f"place of service {place_code} has no care setting")
    return SETTING_BY_PLACE[place_code]
