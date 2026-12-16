from __future__ import annotations

from itertools import combinations
from typing import Any

from app.codes.em import MDM_LEVELS, em_position, highest_supported, lower_em, minutes_needed
from app.codes.mdm import ELEMENT_NEEDS, ELEMENTS, level_rank
from app.services.em_evidence import EvidenceCount

__all__ = [
    "ABSENT",
    "ELEMENTS_TO_MEET",
    "NOT_REQUIRED",
    "PRESENT",
    "TIME_ELEMENT",
    "VERDICTS",
    "gap_elements",
    "level_gaps",
    "level_rows",
    "needed_mdm",
    "reaches",
    "verdict_for",
    "visit_ladder",
    "visit_ladder_for",
]

VERDICTS = {"lower": "upcoded", "raise": "downcoded", "keep": "supported", "review": "unconfirmed"}
TIME_ELEMENT = "time"
PRESENT = "present"
ABSENT = "absent"
NOT_REQUIRED = "not_required"
PROBLEMS = "problems"
ELEMENTS_TO_MEET = 2
TIME_NEED = "a total time of {minutes} minutes or more on the date of service"
ANY_TIME_NEED = "a total time on the date of service"
LADDER_MIN_LEVELS = 2


def verdict_for(action: str) -> str | None:
    return VERDICTS.get(action)


def needed_mdm(code: str | None) -> str | None:
    position = em_position(code) if code else None
    if position is None or position[0].levels[position[1]].mdm not in MDM_LEVELS:
        return None
    family, index = position
    leveled = [item for item in family.levels if item.mdm in MDM_LEVELS]
    return MDM_LEVELS[0] if leveled[0] == family.levels[index] else family.levels[index].mdm


def visit_ladder(code: str | None) -> dict[str, Any] | None:
    position = em_position(code) if code else None
    if position is None or len(position[0].levels) < LADDER_MIN_LEVELS:
        return None
    family = position[0]
    return {
        "family": family.label,
        "levels": [{"code": level.code, "mdm": level.mdm or None} for level in family.levels],
        "mdm_steps": list(MDM_LEVELS),
    }


def visit_ladder_for(billed: str | None, suggested: str | None) -> dict[str, Any] | None:
    return visit_ladder(billed) or visit_ladder(suggested)


def reaches(count: EvidenceCount, code: str) -> bool:
    supported = highest_supported(code, mdm=count.mdm, minutes=count.minutes, service_date=count.service_date)
    return supported is not None and lower_em(code, supported) == code


def level_rows(count: EvidenceCount, code: str | None, *, timed: bool = False) -> list[dict[str, Any]]:
    needed = needed_mdm(code)
    met = {element: _element_met(count, element, needed) for element in ELEMENTS} if needed and not timed else {}
    enough = count.problems is not None and sum(met.values()) >= ELEMENTS_TO_MEET
    rows = [
        {
            "element": element,
            "needed": needed,
            "shown": count.level_of(element),
            "met": met.get(element),
            "component": _component(met[element], enough=enough) if element in met else None,
            "quotes": list(count.quotes_for(element)),
        }
        for element in ELEMENTS
    ]
    minutes = minutes_needed(code, service_date=count.service_date) if code else None
    time_met = None if minutes is None else count.minutes is not None and count.minutes >= minutes
    shown = {"element": TIME_ELEMENT, "needed": minutes, "shown": count.minutes, "met": time_met, "component": None}
    return [*rows, {**shown, "quotes": list(count.quotes_for(TIME_ELEMENT))}]


def level_gaps(count: EvidenceCount, code: str | None) -> list[dict[str, Any]]:
    if code is None or reaches(count, code):
        return []
    needed = needed_mdm(code)
    options = _mdm_options(count, needed) if needed else []
    minutes = minutes_needed(code, service_date=count.service_date)
    if minutes is not None:
        need = TIME_NEED.format(minutes=minutes) if minutes else ANY_TIME_NEED
        options.append({"elements": [TIME_ELEMENT], "needs": [need]})
    return options


def gap_elements(gaps: list[dict[str, Any]]) -> list[str]:
    found = [element for option in gaps for element in option["elements"] if element != TIME_ELEMENT]
    return list(dict.fromkeys(found))


def _mdm_options(count: EvidenceCount, needed: str) -> list[dict[str, Any]]:
    short = [element for element in ELEMENTS if not _element_met(count, element, needed)]
    no_problem = count.problems is None
    missing = max(len(short) - (len(ELEMENTS) - ELEMENTS_TO_MEET), int(no_problem))
    if missing <= 0:
        return []
    return [
        {"elements": list(combo), "needs": [ELEMENT_NEEDS[element][needed] for element in combo]}
        for combo in combinations(short, missing)
        if not no_problem or PROBLEMS in combo
    ]


def _component(met: bool, *, enough: bool) -> str:
    if met:
        return PRESENT
    return NOT_REQUIRED if enough else ABSENT


def _element_met(count: EvidenceCount, element: str, needed: str) -> bool:
    shown = count.level_of(element)
    return shown is not None and level_rank(shown) >= level_rank(needed)
