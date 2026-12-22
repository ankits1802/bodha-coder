from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any, Literal

from app.codes.catalog_pfs import CODES as PFS_CODES
from app.codes.em import is_em_code
from app.codes.icd import format_icd, is_icd_shaped
from app.codes.prolonged import OUTSIDE_FEE_SCHEDULE

CodeType = Literal["CPT", "ICD-10"]
CPT_PATTERN = re.compile(r"^(\d{4}[0-9A-Z]|[A-Z]\d{4})$")
MODIFIER_PATTERN = re.compile(r"^[0-9A-Z]{2}$")
MAX_MODIFIERS = 4
MAX_POINTERS = 4
MIN_UNITS = 1
MAX_UNITS = 99
UNITS_SIGN = "×"
KNOWN_CPT_CODES: frozenset[str] = frozenset(PFS_CODES.split()) | OUTSIDE_FEE_SCHEDULE
_NAMED_PROCEDURE = re.compile(r"\b(\d{4}[0-9A-Z]|[A-Z]\d{4})\b")
_UNITS_SUFFIX = re.compile(r"^(?P<body>.+?)\s*[X×]\s*(?P<units>\d+)$")
_PARTS = re.compile(r"[-\s]+")


class InvalidUnits(ValueError):
    pass


class InvalidPointers(ValueError):
    pass


@dataclass(frozen=True)
class Code:
    code: str
    type: CodeType
    modifiers: tuple[str, ...] = ()
    units: int = 1
    pointers: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not MIN_UNITS <= self.units <= MAX_UNITS:
            raise InvalidUnits(f"{self.code} has {self.units} units; units run from {MIN_UNITS} to {MAX_UNITS}")
        if self.units > 1 and self.type != "CPT":
            raise InvalidUnits(f"{self.code} is a diagnosis code and carries no units")
        if self.pointers:
            _check_pointers(self)

    def label(self) -> str:
        coded = "-".join((self.code, *self.modifiers))
        return f"{coded} {UNITS_SIGN}{self.units}" if self.units > 1 else coded

    def as_text(self) -> str:
        coded = "-".join((self.code, *self.modifiers))
        return f"{coded}x{self.units}" if self.units > 1 else coded

    def as_json(self) -> dict[str, object]:
        value: dict[str, object] = {
            "code": self.code,
            "type": self.type,
            "modifiers": list(self.modifiers),
            "units": self.units,
        }
        return {**value, "pointers": list(self.pointers)} if self.pointers else value

    @classmethod
    def from_json(cls, value: dict[str, Any]) -> Code:
        modifiers = value.get("modifiers") or ()
        units = int(value.get("units", MIN_UNITS))
        pointers = tuple(str(pointer) for pointer in value.get("pointers") or ())
        code_type: CodeType = "CPT" if value["type"] == "CPT" else "ICD-10"
        return cls(str(value["code"]), code_type, tuple(str(m) for m in modifiers), units, pointers)


@dataclass(frozen=True)
class ParsedCodes:
    codes: tuple[Code, ...]
    invalid: tuple[str, ...]


def is_known_cpt(code: str) -> bool:
    return code in KNOWN_CPT_CODES or is_em_code(code)


def procedure_codes_named(text: str) -> frozenset[str]:
    return frozenset(_NAMED_PROCEDURE.findall(text.upper()))


def parse_code_list(text: str) -> ParsedCodes:
    codes: dict[tuple[str, str, tuple[str, ...]], Code] = {}
    invalid: list[str] = []
    for raw in re.split(r"[,;\n]+", text):
        token = raw.strip().upper()
        if not token:
            continue
        parsed = _parse_token(token)
        if parsed is None:
            invalid.append(raw.strip())
        else:
            codes.setdefault(line_key(parsed), parsed)
    return ParsedCodes(tuple(codes.values()), tuple(invalid))


def line_key(code: Code) -> tuple[str, str, tuple[str, ...]]:
    return code.type, code.code, tuple(sorted(code.modifiers))


def _parse_token(token: str) -> Code | None:
    counted = _UNITS_SUFFIX.match(token)
    procedure = _procedure(counted["body"]) if counted else None
    if counted and procedure is not None:
        units = int(counted["units"])
        return Code(procedure.code, "CPT", procedure.modifiers, units) if MIN_UNITS <= units <= MAX_UNITS else None
    procedure = _procedure(token)
    if procedure is not None:
        return procedure
    if _PARTS.search(token):
        return None
    if "." in token and is_icd_shaped(token):
        return Code(format_icd(token), "ICD-10")
    if len(token) == 3 and is_icd_shaped(token):
        return Code(token, "ICD-10")
    return None


def _check_pointers(code: Code) -> None:
    if code.type != "CPT":
        raise InvalidPointers(f"{code.code} is a diagnosis code and points to no diagnosis")
    if len(code.pointers) > MAX_POINTERS:
        raise InvalidPointers(
            f"{code.code} points to {len(code.pointers)} diagnoses; a line points to at most {MAX_POINTERS}"
        )
    if len(set(code.pointers)) != len(code.pointers):
        raise InvalidPointers(f"{code.code} points to the same diagnosis twice")
    unshaped = [pointer for pointer in code.pointers if not is_icd_shaped(pointer)]
    if unshaped:
        raise InvalidPointers(f"{code.code} points to {', '.join(unshaped)}, which is not an ICD-10-CM code")


def _procedure(text: str) -> Code | None:
    base, *modifiers = _PARTS.split(text)
    if (
        CPT_PATTERN.match(base)
        and len(modifiers) <= MAX_MODIFIERS
        and all(MODIFIER_PATTERN.match(m) for m in modifiers)
    ):
        return Code(base, "CPT", tuple(modifiers))
    return None


def format_code_list(codes: tuple[Code, ...] | list[Code]) -> str:
    return ", ".join(code.label() for code in codes)


def with_pointers(codes: Sequence[Code], pointers: Mapping[str, Sequence[str]]) -> tuple[Code, ...]:
    diagnoses = {code.code for code in codes if code.type == "ICD-10"}
    return tuple(
        replace(code, pointers=tuple(item for item in pointers[code.code] if item in diagnoses))
        if code.type == "CPT" and code.code in pointers
        else code
        for code in codes
    )


def claim_changes(final: Iterable[Code], billed: Iterable[Code]) -> int:
    after, before = _lines_by_code(final), _lines_by_code(billed)
    return sum(_line_changes(after.get(key, []), before.get(key, [])) for key in after.keys() | before.keys())


def _lines_by_code(codes: Iterable[Code]) -> dict[tuple[str, str], list[tuple[tuple[str, ...], int]]]:
    lines: dict[tuple[str, str], list[tuple[tuple[str, ...], int]]] = {}
    for code in codes:
        lines.setdefault((code.type, code.code), []).append((code.modifiers, code.units))
    return lines


def _line_changes(after: list[tuple[tuple[str, ...], int]], before: list[tuple[tuple[str, ...], int]]) -> int:
    same = sum((Counter(after) & Counter(before)).values())
    return max(len(after), len(before)) - same
