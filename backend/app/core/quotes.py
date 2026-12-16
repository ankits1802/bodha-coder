from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

__all__ = ["MIN_QUOTE_CHARACTERS", "NoteQuotes", "folded_text", "folded_words"]

MIN_QUOTE_CHARACTERS = 3
_LINE_HYPHEN = re.compile(r"(\w)-[ \t]*\r?\n[ \t]*(\w)")
_NOT_WORD = re.compile(r"[\W_]+")


def folded_text(text: str) -> str:
    joined = _LINE_HYPHEN.sub(r"\1\2", unicodedata.normalize("NFKC", text))
    return _NOT_WORD.sub(" ", joined.casefold()).strip()


def folded_words(text: str) -> frozenset[str]:
    return frozenset(folded_text(text).split())


@dataclass(frozen=True)
class NoteQuotes:
    text: str
    _folded: str = field(init=False, repr=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "_folded", f" {folded_text(self.text)} ")

    def contains(self, quote: str) -> bool:
        needle = folded_text(quote)
        if sum(char.isalnum() for char in needle) < MIN_QUOTE_CHARACTERS:
            return False
        return f" {needle}" in self._folded
