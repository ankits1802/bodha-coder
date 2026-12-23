from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.codes.claim_fields import FACILITY_PLACES, clia_number
from app.codes.npi import is_valid_npi
from app.core.deps import Actor
from app.core.errors import Conflict, Invalid, NotFound
from app.models import Practice, new_id
from app.services.audit_log import record_access, record_activity
from app.services.claim_text import CITY, ORGANIZATION, STREET, claim_state, claim_text, zip_plus_four
from app.services.payers import locked_practice

__all__ = [
    "add_facility",
    "change_facility",
    "facilities_view",
    "facility_list",
    "practice_clia",
    "remove_facility",
    "save_clia",
]

SECTION = "facilities"
LIST_KEY = "list"
CLIA_KEY = "clia_number"
MAX_FACILITIES = 200


def facility_list(practice: Practice) -> list[dict[str, Any]]:
    return list(_section(practice).get(LIST_KEY, []))


def practice_clia(practice: Practice) -> str | None:
    return _section(practice).get(CLIA_KEY) or None


def facilities_view(practice: Practice) -> dict[str, Any]:
    return {
        "facilities": facility_list(practice),
        "place_codes": sorted(FACILITY_PLACES),
        "clia_number": practice_clia(practice),
    }


async def add_facility(db: AsyncSession, actor: Actor, values: Mapping[str, Any]) -> dict[str, Any]:
    practice = await locked_practice(db, actor)
    listed = facility_list(practice)
    if len(listed) >= MAX_FACILITIES:
        raise Conflict(f"a practice can list at most {MAX_FACILITIES} facilities")
    facility = {"id": new_id(), **_validated(values, listed)}
    _store(practice, {LIST_KEY: [*listed, facility]})
    _record(db, actor, "facility added", facility["name"])
    await db.commit()
    return facility


async def change_facility(db: AsyncSession, actor: Actor, facility_id: str, values: Mapping[str, Any]) -> None:
    practice = await locked_practice(db, actor)
    listed = facility_list(practice)
    _find(listed, facility_id)
    others = [item for item in listed if item["id"] != facility_id]
    changed = {"id": facility_id, **_validated(values, others)}
    _store(practice, {LIST_KEY: [changed if item["id"] == facility_id else item for item in listed]})
    _record(db, actor, "facility changed", changed["name"])
    await db.commit()


async def remove_facility(db: AsyncSession, actor: Actor, facility_id: str) -> None:
    practice = await locked_practice(db, actor)
    listed = facility_list(practice)
    removed = _find(listed, facility_id)
    _store(practice, {LIST_KEY: [item for item in listed if item["id"] != facility_id]})
    _record(db, actor, "facility removed", removed["name"])
    await db.commit()


async def save_clia(db: AsyncSession, actor: Actor, text: str | None) -> None:
    number = clia_number(text) if text and text.strip() else None
    if text and text.strip() and number is None:
        raise Invalid("the CLIA number is 10 characters, like 05D1234567")
    practice = await locked_practice(db, actor)
    _store(practice, {CLIA_KEY: number})
    _record(db, actor, "setup saved", CLIA_KEY)
    await db.commit()


def _record(db: AsyncSession, actor: Actor, action: str, detail: str) -> None:
    record_activity(db, actor, action, practice_id=actor.practice_id, detail=detail)
    record_access(db, actor, action, detail=detail)


def _section(practice: Practice) -> dict[str, Any]:
    return dict(practice.setup.get(SECTION) or {})


def _store(practice: Practice, values: Mapping[str, Any]) -> None:
    practice.setup = {**practice.setup, SECTION: {**_section(practice), **values}}


def _find(listed: Sequence[dict[str, Any]], facility_id: str) -> dict[str, Any]:
    for facility in listed:
        if facility["id"] == facility_id:
            return facility
    raise NotFound("facility not found")


def _validated(values: Mapping[str, Any], others: Sequence[dict[str, Any]]) -> dict[str, Any]:
    name = claim_text(values.get("name"), ORGANIZATION, "the facility's name")
    npi = str(values.get("npi") or "").strip() or None
    if values.get("place_code") not in FACILITY_PLACES:
        raise Invalid("choose a place of service that is a facility")
    if npi is not None and not is_valid_npi(npi):
        raise Invalid(f"{npi} is not a valid NPI")
    if any(other["name"].casefold() == name.casefold() for other in others):
        raise Conflict(f"{name} is already in the facility list")
    street_2 = values.get("street_2")
    return {
        "name": name,
        "place_code": values["place_code"],
        "npi": npi,
        "street": claim_text(values.get("street"), STREET, "the street address"),
        "street_2": claim_text(street_2, STREET, "the second address line") if street_2 else None,
        "city": claim_text(values.get("city"), CITY, "the city"),
        "state": claim_state(str(values.get("state") or "")),
        "zip_code": zip_plus_four(values.get("zip_code"), "the ZIP code"),
    }
