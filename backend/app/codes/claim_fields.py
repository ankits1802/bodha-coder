from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from app.codes.billing_codes import Code
from app.codes.places import INPATIENT_PLACE

__all__ = [
    "ADMISSION_PLACES",
    "FACILITY_PLACES",
    "NDC_UNITS",
    "ClaimNeeds",
    "claim_needs",
    "clia_number",
    "DRUG_LINE_LENGTH",
    "drug_line",
    "ndc_digits",
]

ADMISSION_PLACES = frozenset({INPATIENT_PLACE, "51"})
FACILITY_PLACES = frozenset(
    {"13", "14", "19", "21", "22", "23", "24", "31", "32", "33", "34", "51", "52", "53", "54", "55", "56", "61", "62"}
)
DRUG_LINE_LENGTH = 17
NDC_UNITS = ("ML", "UN", "GR", "ME", "F2")
WAIVED_TEST = "QW"
DRUG_CODE = re.compile(r"^J\d{4}$")
LAB_CODES = range(80047, 89399)
CLIA = re.compile(r"^\d{2}D\d{7}$")
NDC_LABELER, NDC_PRODUCT, NDC_PACKAGE = 5, 4, 2


@dataclass(frozen=True)
class ClaimNeeds:
    facility: bool
    admission: bool
    lab: bool
    clia: bool
    drugs: Mapping[str, int]


def claim_needs(place_code: str, codes: Iterable[Code]) -> ClaimNeeds:
    procedures = [code for code in codes if code.type != "ICD-10"]
    drugs: Counter[str] = Counter()
    for code in procedures:
        if DRUG_CODE.fullmatch(code.code):
            drugs[drug_line(code.code, code.modifiers)] += code.units
    waived = any(WAIVED_TEST in code.modifiers for code in procedures)
    return ClaimNeeds(
        facility=place_code in FACILITY_PLACES,
        admission=place_code in ADMISSION_PLACES,
        lab=waived or any(_is_lab(code.code) for code in procedures),
        clia=waived,
        drugs=dict(drugs),
    )


def drug_line(code: str, modifiers: Iterable[str]) -> str:
    return "-".join((code, *sorted(modifiers)))


def clia_number(text: str) -> str | None:
    clean = "".join(text.split()).upper()
    return clean if CLIA.fullmatch(clean) else None


def ndc_digits(text: str) -> str | None:
    parts = "".join(text.split()).split("-")
    if not all(part.isdecimal() and part.isascii() for part in parts):
        return None
    if len(parts) == 1:
        return parts[0] if len(parts[0]) == NDC_LABELER + NDC_PRODUCT + NDC_PACKAGE else None
    return _padded(parts)


def _padded(parts: Sequence[str]) -> str | None:
    sizes = (NDC_LABELER, NDC_PRODUCT, NDC_PACKAGE)
    if len(parts) != len(sizes) or any(len(part) > size for part, size in zip(parts, sizes, strict=True)):
        return None
    if sum(map(len, parts)) < sum(sizes) - 1:
        return None
    return "".join(part.zfill(size) for part, size in zip(parts, sizes, strict=True))


def _is_lab(code: str) -> bool:
    return code.isdecimal() and int(code) in LAB_CODES
