from __future__ import annotations

import re

from app.core.quotes import folded_text

__all__ = ["MIN_CHRONIC_WOUNDS", "debrides_many_wounds"]

MIN_CHRONIC_WOUNDS = 4
MAX_WOUND_COUNT = 20
WORDS_TO_WOUNDS = 4
COUNT_WORDS = {
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
}
WOUNDS = frozenset({"wounds", "ulcers", "ulcerations", "injuries", "lesions"})
NOT_A_COUNT = frozenset({"stage", "grade", "category", "wagner", "class", "type", "level", "wound", "ulcer", "number"})
NOT_A_COUNT_AFTER = frozenset(
    {
        "cm",
        "mm",
        "cm2",
        "x",
        "by",
        "sq",
        "inch",
        "inches",
        "percent",
        "day",
        "days",
        "week",
        "weeks",
        "month",
        "months",
        "yo",
        "y",
        "year",
        "years",
        "yr",
        "yrs",
        "old",
    }
)
DEBRIDEMENT = re.compile(r"\bdebrid\w*")
SHARP_DEBRIDEMENT = re.compile(
    r"\b(sharp|excisional|surgical|selective|scalpel|curette\w*)\b(?: \w+){0,3}? debrid\w*|"
    r"\bdebrid\w*(?: \w+){0,3}? (sharp|excisional|surgical|scalpel|curette\w*)\b"
)
NEGATED = re.compile(
    r"\b(no|not|without|declin\w*|defer\w*|refus\w*|hold|held|postpon\w*|none|avoid\w*)\b(?: \w+){0,3}? debrid\w*|"
    r"\bdebrid\w*(?: \w+){0,2}? (not|deferred|declined|refused|held|postponed|unnecessary|contraindicated)\b"
)
BONE = re.compile(r"\b(bone|osseous|osteomyelitis)\b")
CHRONIC = re.compile(r"\b(chronic|severe|non ?healing|nonhealing)\b")


def debrides_many_wounds(text: str) -> bool:
    folded = folded_text(text)
    if NEGATED.search(folded) or not SHARP_DEBRIDEMENT.search(folded):
        return False
    if not BONE.search(folded) or not CHRONIC.search(folded):
        return False
    words = folded.split()
    return any(_counts_wounds(words, index) for index in range(len(words)))


def _counts_wounds(words: list[str], index: int) -> bool:
    number = _count_of(words[index])
    if number is None or not MIN_CHRONIC_WOUNDS <= number <= MAX_WOUND_COUNT:
        return False
    if index > 0 and words[index - 1] in NOT_A_COUNT:
        return False
    if index + 1 < len(words) and words[index + 1] in NOT_A_COUNT_AFTER:
        return False
    return any(word in WOUNDS for word in words[index + 1 : index + 2 + WORDS_TO_WOUNDS])


def _count_of(word: str) -> int | None:
    if word.isdigit():
        return int(word)
    return COUNT_WORDS.get(word)
