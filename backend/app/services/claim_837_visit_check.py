from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal

from app.codes.claim_fields import ADMISSION_PLACES, NDC_UNITS, clia_number
from app.codes.npi import is_valid_npi
from app.services.x12 import Segment

__all__ = ["drug_problems", "visit_problems"]

NDC = re.compile(r"^\d{11}$")
QUANTITY = re.compile(r"^\d{1,7}(\.\d{1,3})?$")
CLAIM_ORDER = ("CLM", "DTP", "REF", "HI", "NM1*DN", "NM1*82", "PRV", "NM1*77", "N3", "N4")


def visit_problems(head: Sequence[Segment]) -> list[str]:
    problems = _order(head)
    place = head[0].parts(5)[0] if head[0].parts(5) else ""
    admitted = _find(head, "DTP", "435")
    if place in ADMISSION_PLACES and admitted is None:
        problems.append(f"{_at(head[0])}: an inpatient claim needs DTP*435")
    if admitted is not None and not _is_day(admitted):
        problems.append(f"{_at(admitted)}: DTP*435 must hold D8 and a date")
    clia = _find(head, "REF", "X4")
    if clia is not None and clia_number(clia.get(2)) is None:
        problems.append(f"{_at(clia)}: REF02 is not a CLIA number")
    for entity, kind in (("DN", "1"), ("77", "2")):
        name = _find(head, "NM1", entity)
        problems += _name(name, kind) if name is not None else []
    return problems


def drug_problems(line: Sequence[Segment]) -> list[str]:
    named, counted = _find(line, "LIN"), _find(line, "CTP")
    if named is None and counted is None:
        return []
    if named is None or counted is None:
        return [f"{_at(line[0])}: LIN and CTP go together"]
    problems = []
    if named.get(2) != "N4" or NDC.fullmatch(named.get(3)) is None:
        problems.append(f"{_at(named)}: LIN must hold N4 and an NDC of 11 digits")
    quantity = counted.get(4)
    if QUANTITY.fullmatch(quantity) is None or Decimal(quantity) <= 0 or counted.get(5) not in NDC_UNITS:
        problems.append(f"{_at(counted)}: CTP must hold a quantity and its unit")
    return problems


def _order(head: Sequence[Segment]) -> list[str]:
    seen = [_place_in_claim(segment) for segment in head]
    unknown = [segment for segment, place in zip(head, seen, strict=True) if place < 0]
    if unknown:
        return [f"{_at(unknown[0])}: this segment does not belong to the claim"]
    if seen != sorted(set(seen)):
        return [f"{_at(head[0])}: the claim's segments are out of order or repeated"]
    return []


def _place_in_claim(segment: Segment) -> int:
    name = f"NM1*{segment.get(1)}" if segment.id == "NM1" else segment.id
    return CLAIM_ORDER.index(name) if name in CLAIM_ORDER else -1


def _name(name: Segment, kind: str) -> list[str]:
    problems = []
    if name.get(2) != kind or not name.get(3) or (kind == "1" and not name.get(4)):
        problems.append(f"{_at(name)}: NM1*{name.get(1)} needs its full name")
    needs_npi = kind == "1" or bool(name.get(8) or name.get(9))
    if needs_npi and (name.get(8) != "XX" or not is_valid_npi(name.get(9))):
        problems.append(f"{_at(name)}: NM109 is not a valid NPI")
    return problems


def _is_day(segment: Segment) -> bool:
    try:
        datetime.strptime(segment.get(3), "%Y%m%d")
    except ValueError:
        return False
    return segment.get(2) == "D8"


def _find(segments: Sequence[Segment], name: str, qualifier: str | None = None) -> Segment | None:
    return next(
        (item for item in segments if item.id == name and (qualifier is None or item.get(1) == qualifier)), None
    )


def _at(segment: Segment) -> str:
    return f"{segment.id} at segment {segment.position}"
