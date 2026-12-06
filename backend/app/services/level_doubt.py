from __future__ import annotations

import math
import random
from collections.abc import Mapping
from typing import Any

from app.codes.em import MDM_LEVELS, highest_supported, minutes_needed
from app.codes.mdm import ELEMENTS, level_rank
from app.services.level_card import ELEMENTS_TO_MEET, needed_mdm

__all__ = [
    "ANSWERS_DIFFER",
    "DOUBT_KEYS",
    "DOUBT_SHARE_PERCENT",
    "FEWEST_ELEMENTS",
    "MAX_DOUBT_PICKS",
    "QUOTES_DROPPED",
    "doubt_cap",
    "doubt_signs",
    "least_certain",
]

ANSWERS_DIFFER = "answers_differ"
QUOTES_DROPPED = "quotes_dropped"
FEWEST_ELEMENTS = "fewest_elements"
DOUBT_KEYS = ("rail", "model_code", "mdm_level", "mdm_elements", "time_minutes", "unverified")
DOUBT_SHARE_PERCENT = 20
MAX_DOUBT_PICKS = 5


def doubt_signs(detail: Mapping[str, Any], code: str | None) -> tuple[str, ...]:
    signs = (
        (ANSWERS_DIFFER, _answers_differ(detail)),
        (QUOTES_DROPPED, bool(detail.get("unverified"))),
        (FEWEST_ELEMENTS, _on_fewest_elements(detail, code)),
    )
    return tuple(sign for sign, shown in signs if shown)


def doubt_cap(sample: int) -> int:
    if sample <= 0:
        return 0
    return min(MAX_DOUBT_PICKS, math.ceil(sample * DOUBT_SHARE_PERCENT / 100))


def least_certain(doubts: Mapping[str, int], cap: int, rng: random.Random) -> list[str]:
    doubted = sorted(note_id for note_id, doubt in doubts.items() if doubt > 0)
    shuffled = rng.sample(doubted, len(doubted))
    return sorted(shuffled, key=lambda note_id: -doubts[note_id])[: max(cap, 0)]


def _answers_differ(detail: Mapping[str, Any]) -> bool:
    if detail.get("rail"):
        return True
    model_code = detail.get("model_code")
    if not isinstance(model_code, str):
        return False
    minutes = detail.get("time_minutes")
    evidence = highest_supported(
        model_code, mdm=detail.get("mdm_level"), minutes=minutes if isinstance(minutes, int) else None
    )
    return evidence is not None and evidence != model_code


def _on_fewest_elements(detail: Mapping[str, Any], code: str | None) -> bool:
    needed = needed_mdm(code)
    elements = detail.get("mdm_elements")
    if code is None or needed is None or not isinstance(elements, Mapping):
        return False
    met = sum(_reaches(elements.get(element), needed) for element in ELEMENTS)
    return met == ELEMENTS_TO_MEET and not _time_reaches(detail.get("time_minutes"), code)


def _reaches(element: Any, needed: str) -> bool:
    level = element.get("level") if isinstance(element, Mapping) else None
    return level in MDM_LEVELS and level_rank(level) >= level_rank(needed)


def _time_reaches(minutes: Any, code: str) -> bool:
    threshold = minutes_needed(code)
    return threshold is not None and isinstance(minutes, int) and minutes >= threshold
