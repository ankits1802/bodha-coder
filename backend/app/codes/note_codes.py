from __future__ import annotations

import re
from dataclasses import dataclass

from app.codes.billing_codes import MAX_MODIFIERS, Code
from app.codes.em import is_em_code
from app.codes.modifiers import VISIT_MODIFIERS

__all__ = [
    "CLOSING_LINES",
    "LABEL_REACH",
    "WrittenCode",
    "stated_visit_codes",
    "visit_code_in_note",
    "written_visit_codes",
]

LABEL_REACH = 30
CLOSING_LINES = 12
_LABEL = re.compile(r"\b(?:cpt|codes?|coded|e/?m|level|bill(?:ed|ing)?|charge[ds]?|service)\b", re.IGNORECASE)
_LABEL_AT_END = re.compile(_LABEL.pattern + r"\W*$", re.IGNORECASE)
_VISIT_CODE = re.compile(r"(?<![\d./])\b(9\d{4})\b(?!/)(?!\.\d)(?!-\d{4}(?!\d))((?:-[0-9A-Za-z]{2}\b)*)")
_NOT_A_VISIT_CODE = re.compile(
    r"(?:\bWA|(?i:\bwashington|\bzip(?:\s*code)?|\bpostal\s*code|\bmrn|\bid|\baccount(?:\s*(?:no|number))?"
    r"|\bacct|\broom|\bphone|\bfax|#))\W*$"
)
_NOT_STATED_AFTER = re.compile(
    r"(?i:\bno|\bnumber|\bnum|\bnbr|\bbed|\bunit|\bpager|\bbox|\bsuite|\bste|\bapt|\bfull\s*code|\bcode\s*status)\W*$"
)
_ADDRESS = re.compile(
    r"\b(?:address|addr|street|avenue|blvd|boulevard|suite|p\.?\s*o\.?\s*box|zip|postal)\b", re.IGNORECASE
)
_UNCHECKED_BOX = re.compile(r"(?:\[\s*\]|\(\s*\)|[\u2610\u25a1])[\s:.-]*$")
_OTHER_TIME = re.compile(
    r"\b(?:next|last|prior|previous|preceding|earlier|upcoming|future|ago|yesterday|tomorrow)\b", re.IGNORECASE
)
_CLAUSE_END = re.compile(r"[.;,]")
_SIGNED_BY = re.compile(r"(?:\b(?:md|do|np|pa(?:-c)?|aprn|arnp|fnp|dnp)|\bsigned(?:\s+by)?)\W*$", re.IGNORECASE)
_EDGE = " \t-*•.,;:()[]"


@dataclass(frozen=True)
class WrittenCode:
    code: str
    modifiers: tuple[str, ...]
    quote: str
    stated: bool


@dataclass(frozen=True)
class _Line:
    text: str
    closing: bool
    under_label: bool


def written_visit_codes(text: str) -> tuple[WrittenCode, ...]:
    lines = [line for line in text.splitlines() if line.strip()]
    closing_from = len(lines) - CLOSING_LINES
    found: list[WrittenCode] = []
    for index, line in enumerate(lines):
        under_label = index > 0 and _labels_the_next_line(lines[index - 1])
        found += _line_codes(_Line(line, index >= closing_from, under_label))
    return tuple(found)


def stated_visit_codes(text: str) -> tuple[WrittenCode, ...]:
    return tuple(item for item in written_visit_codes(text) if item.stated)


def visit_code_in_note(text: str) -> Code | None:
    written = written_visit_codes(text)
    stated = [item for item in written if item.stated]
    if not stated or len({item.code for item in written}) != 1:
        return None
    modifiers = {item.modifiers for item in stated if item.modifiers}
    return Code(stated[0].code, "CPT", modifiers.pop() if len(modifiers) == 1 else ())


def _line_codes(line: _Line) -> list[WrittenCode]:
    found: list[WrittenCode] = []
    run: tuple[int, int] | None = None
    for match in _VISIT_CODE.finditer(line.text):
        if not is_em_code(match[1]) or _NOT_A_VISIT_CODE.search(line.text[: match.start()]):
            continue
        start = _labelled_from(line.text, match.start(), run)
        stated = _is_stated(line, match, start)
        found.append(WrittenCode(match[1], _modifiers(match[2]), _quote(line, match, start, stated), stated))
        run = (start, match.end()) if stated and start is not None else run
    return found


def _is_stated(line: _Line, match: re.Match[str], start: int | None) -> bool:
    if _refused(line.text[: match.start()]) or _OTHER_TIME.search(_clause_after(line.text, match.end())):
        return False
    if start is not None:
        return _OTHER_TIME.search(line.text[start : match.start()]) is None
    return _stands_alone(line, match)


def _quote(line: _Line, match: re.Match[str], start: int | None, stated: bool) -> str:
    if not stated:
        return match[0]
    return line.text[start : match.end()].strip() if start is not None else line.text.strip()


def _refused(before: str) -> bool:
    return any(pattern.search(before) for pattern in (_NOT_STATED_AFTER, _ADDRESS, _UNCHECKED_BOX))


def _labels_the_next_line(line: str) -> bool:
    if _LABEL_AT_END.search(line) is None or _NOT_A_VISIT_CODE.search(line) or _refused(line):
        return False
    return _OTHER_TIME.search(re.split(r"[.;]", line)[-1]) is None


def _clause_after(line: str, at: int) -> str:
    return _CLAUSE_END.split(line[at:], maxsplit=1)[0]


def _labelled_from(line: str, at: int, run: tuple[int, int] | None) -> int | None:
    reached = [label.start() for label in _LABEL.finditer(line, 0, at) if _within_reach(line[label.end() : at])]
    if reached:
        return reached[0]
    if run is not None and _within_reach(line[run[1] : at]):
        return run[0]
    return None


def _within_reach(gap: str) -> bool:
    return len(gap) <= LABEL_REACH and "." not in gap


def _stands_alone(line: _Line, match: re.Match[str]) -> bool:
    before, after = line.text[: match.start()].strip(_EDGE), line.text[match.end() :].strip(_EDGE)
    if line.under_label and not before and not after:
        return True
    return line.closing and _SIGNED_BY.search(before) is not None


def _modifiers(text: str) -> tuple[str, ...]:
    return tuple(part for part in text.upper().split("-") if part in VISIT_MODIFIERS)[:MAX_MODIFIERS]
