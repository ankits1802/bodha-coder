from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from app.codes.billing_codes import KNOWN_CPT_CODES, parse_code_list
from app.codes.project_rules import MAX_RULE_CODES

__all__ = ["MAX_OFFERED_CODES", "MAX_PARTS", "MAX_PART_CHARACTERS", "DraftRequest", "draft_request", "request_parts"]

MAX_PARTS = 20
MAX_PART_CHARACTERS = 500
MAX_OFFERED_CODES = 40
SENTENCE_ENDS = re.compile(r"(?<=[.!?;])\s+")
ABBREVIATIONS = frozenset(
    {"e.g.", "i.e.", "eg.", "ie.", "dr.", "drs.", "mr.", "mrs.", "ms.", "vs.", "approx.", "pt.", "pts.", "hx.", "dx."}
)
CODE_TOKENS = re.compile(r"\b(?:[0-9]{4}[0-9A-Z]|[A-Z][0-9]{4})\b")
CODE_RANGES = re.compile(r"\b([A-Z]?)([0-9]{4,5})\s*(?:-|–|—|TO|THROUGH|THRU)\s*\1([0-9]{4,5})\b")
CODE_LENGTH = 5


@dataclass(frozen=True)
class DraftRequest:
    parts: tuple[str, ...]
    codes: tuple[str, ...]
    left_out: tuple[str, ...] = ()


def request_parts(text: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    pieces = [piece for sentence in _sentences(text) for piece in _pieces(sentence)]
    return tuple(pieces[:MAX_PARTS]), tuple(pieces[MAX_PARTS:])


def draft_request(text: str, project_codes: Sequence[str] | None) -> DraftRequest:
    parts, left_out = request_parts(text)
    named = parse_code_list(", ".join(_written_codes(text.upper())))
    found = [code.code for code in named.codes if code.type == "CPT"]
    return DraftRequest(parts, tuple(dict.fromkeys([*found, *(project_codes or ())])), left_out)


def _sentences(text: str) -> Iterator[str]:
    for line in text.splitlines():
        start = 0
        for end in SENTENCE_ENDS.finditer(line):
            before = line[start : end.start()]
            if _ends_in_abbreviation(before):
                continue
            yield " ".join(before.split())
            start = end.end()
        yield " ".join(line[start:].split())


def _ends_in_abbreviation(text: str) -> bool:
    words = text.split()
    return bool(words) and words[-1].lstrip("([\"'").lower() in ABBREVIATIONS


def _pieces(sentence: str) -> Iterator[str]:
    current = ""
    for word in sentence.split():
        for chunk in (word[at : at + MAX_PART_CHARACTERS] for at in range(0, len(word), MAX_PART_CHARACTERS)):
            if current and len(current) + 1 + len(chunk) > MAX_PART_CHARACTERS:
                yield current
                current = chunk
            else:
                current = f"{current} {chunk}" if current else chunk
    if current:
        yield current


def _written_codes(text: str) -> list[str]:
    placed: list[tuple[int, list[str]]] = []
    for found in CODE_RANGES.finditer(text):
        placed.append((found.start(), _range_codes(found)))
    single = CODE_RANGES.sub(lambda found: " " * len(found.group(0)), text)
    placed.extend((found.start(), [found.group(0)]) for found in CODE_TOKENS.finditer(single))
    return [code for _, codes in sorted(placed, key=lambda item: item[0]) for code in codes]


def _range_codes(found: re.Match[str]) -> list[str]:
    prefix, first, last = found.groups()
    if len(first) != len(last) or len(prefix) + len(first) != CODE_LENGTH:
        return []
    start, end = int(first), int(last)
    if not 0 < end - start < MAX_RULE_CODES:
        return []
    named = (f"{prefix}{number:0{len(first)}d}" for number in range(start, end + 1))
    return [code for code in named if code in KNOWN_CPT_CODES]
