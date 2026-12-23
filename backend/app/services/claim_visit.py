from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.codes.claim_fields import NDC_UNITS, ClaimNeeds, claim_needs, clia_number, ndc_digits
from app.codes.npi import is_valid_npi
from app.core.errors import Invalid
from app.models import ClaimDetail, Note, Practice
from app.services.claim_drugs import stored_drug
from app.services.claim_snapshots import latest_snapshots, snapshot_codes
from app.services.claim_text import NAME, claim_text
from app.services.facilities import facility_list, practice_clia

__all__ = ["VISIT_FIELDS", "ClaimVisit", "claim_visit", "validated_visit", "visit_view"]

VISIT_FIELDS = (
    "facility_id",
    "admission_date",
    "referring_last",
    "referring_first",
    "referring_npi",
    "clia_number",
    "drugs",
)
QUANTITY = re.compile(r"^\d{1,7}(\.\d{1,3})?$")


@dataclass(frozen=True)
class ClaimVisit:
    needs: ClaimNeeds
    place_code: str
    service_date: date
    facilities: tuple[Mapping[str, Any], ...]
    clia_number: str | None


async def claim_visit(db: AsyncSession, practice: Practice, note: Note) -> ClaimVisit:
    snapshot = (await latest_snapshots(db, [note.id])).get(note.id)
    codes = snapshot_codes(snapshot) if snapshot is not None else ()
    return ClaimVisit(
        needs=claim_needs(note.place_code, codes),
        place_code=note.place_code,
        service_date=note.service_date,
        facilities=tuple(facility_list(practice)),
        clia_number=practice_clia(practice),
    )


def visit_view(visit: ClaimVisit, earlier: ClaimDetail | None = None) -> dict[str, Any]:
    return {
        "needs_facility": visit.needs.facility,
        "needs_admission": visit.needs.admission,
        "has_lab": visit.needs.lab,
        "drugs": [{"code": line, "units": units} for line, units in visit.needs.drugs.items()],
        "facilities": [{key: item[key] for key in ("id", "name", "place_code")} for item in visit.facilities],
        "suggested_facility": _suggested_facility(visit, earlier),
        "clia_number": visit.clia_number,
    }


def _suggested_facility(visit: ClaimVisit, earlier: ClaimDetail | None) -> str | None:
    if not visit.needs.facility:
        return None
    fitting = [item["id"] for item in visit.facilities if item["place_code"] == visit.place_code]
    if earlier is not None and earlier.facility_id in fitting:
        return earlier.facility_id
    return fitting[0] if len(fitting) == 1 else None


def validated_visit(values: Mapping[str, Any], visit: ClaimVisit) -> dict[str, Any]:
    needs = visit.needs
    return {
        "facility_id": _facility(values["facility_id"], visit) if needs.facility else None,
        "admission_date": _admission(values["admission_date"], visit) if needs.admission else None,
        **_referring(values),
        "clia_number": _clia(values["clia_number"]) if needs.lab else None,
        "drugs": _drugs(values["drugs"], tuple(needs.drugs)) or None,
    }


def _facility(facility_id: str | None, visit: ClaimVisit) -> str | None:
    if facility_id and facility_id not in {item["id"] for item in visit.facilities}:
        raise Invalid("choose a facility from the list")
    return facility_id or None


def _admission(day: date | None, visit: ClaimVisit) -> date | None:
    if day is not None and day > visit.service_date:
        raise Invalid("the admission date must not fall after the date of service")
    return day


def _referring(values: Mapping[str, Any]) -> dict[str, str | None]:
    names = ("referring_last", "referring_first", "referring_npi")
    last, first, npi = ((values[name] or "").strip() for name in names)
    if not (last or first or npi):
        return dict.fromkeys(names)
    if not is_valid_npi(npi):
        raise Invalid("the referring provider needs a valid NPI")
    return {
        "referring_last": claim_text(last, NAME, "the referring provider's last name"),
        "referring_first": claim_text(first, NAME, "the referring provider's first name"),
        "referring_npi": npi,
    }


def _clia(text: str | None) -> str | None:
    if not (text or "").strip():
        return None
    number = clia_number(str(text))
    if number is None:
        raise Invalid("the CLIA number is 10 characters, like 05D1234567")
    return number


def _drugs(drugs: Sequence[Mapping[str, str]], lines: Sequence[str]) -> list[dict[str, Any]]:
    found = {drug["code"]: _drug(drug) for drug in drugs}
    if len(found) != len(drugs) or set(found) - set(lines):
        raise Invalid("name each of this claim's drug codes once")
    return [found[line] for line in lines if line in found]


def _drug(drug: Mapping[str, str]) -> dict[str, Any]:
    line, ndc, quantity = drug["code"], ndc_digits(drug["ndc"]), drug["quantity"].strip()
    if ndc is None:
        raise Invalid(f"the NDC for {line} needs 11 digits, or its three parts with hyphens")
    if QUANTITY.fullmatch(quantity) is None or Decimal(quantity) <= 0:
        raise Invalid(f"the quantity for {line} must be a number above zero with at most 3 decimals")
    if drug["unit"] not in NDC_UNITS:
        raise Invalid(f"the unit for {line} must be one of: {', '.join(NDC_UNITS)}")
    return stored_drug(line, ndc=ndc, quantity=quantity, unit=drug["unit"])
