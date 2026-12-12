from __future__ import annotations

import re

from app.core.quotes import folded_text

__all__ = ["MIN_CHRONIC_WOUNDS", "debrides_many_wounds"]

MIN_CHRONIC_WOUNDS = 4
WORDS_BEFORE_WOUND = 4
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
WOUND_WORDS = frozenset({"wound", "wounds", "ulcer", "ulcers", "ulceration", "ulcerations"})
NOT_A_COUNT = frozenset({"stage", "grade", "category", "wagner", "class", "type", "level"})
NOT_A_COUNT_AFTER = frozenset(
    {"cm", "mm", "cm2", "x", "by", "sq", "inch", "inches", "percent", "day", "days", "week", "weeks", "month", "months"}
)
DEBRIDEMENT = re.compile(r"\bdebrid\w*")


def debrides_many_wounds(text: str) -> bool:
    words = folded_text(text).split()
    return bool(DEBRIDEMENT.search(" ".join(words))) and any(
        _counts_wounds(words, index) for index in range(len(words))
    )


def _counts_wounds(words: list[str], index: int) -> bool:
    number = _count_of(words[index])
    if number is None or number < MIN_CHRONIC_WOUNDS:
        return False
    if index > 0 and words[index - 1] in NOT_A_COUNT:
        return False
    if index + 1 < len(words) and words[index + 1] in NOT_A_COUNT_AFTER:
        return False
    return any(word in WOUND_WORDS for word in words[index + 1 : index + 1 + WORDS_BEFORE_WOUND])


def _count_of(word: str) -> int | None:
    if word.isdigit():
        return int(word)
    return COUNT_WORDS.get(word)
