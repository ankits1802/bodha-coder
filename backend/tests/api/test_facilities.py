from __future__ import annotations

from datetime import date, timedelta

import pytest
from sqlalchemy import select, update

from app.core.db import SessionFactory
from app.models import Activity, Note
from tests.api.claim_helpers import DETAILS, approved_note, ok
from tests.api.membership_helpers import access_log
from tests.builders import invite_member, sign_in

FACILITIES = "/api/practice/facilities"
CEDAR = {
    "name": "Cedar Grove Nursing Center",
    "place_code": "32",
    "npi": "1245319599",
    "street": "410 Orchard Rd",
    "city": "Naperville",
    "state": "il",
    "zip_code": "60540-1234",
}


async def _moved(note_id: str, place_code: str) -> date:
    async with SessionFactory() as db:
        await db.execute(update(Note).where(Note.id == note_id).values(place_code=place_code))
        await db.commit()
        return (await db.scalars(select(Note.service_date).where(Note.id == note_id))).one()


async def test_a_facility_is_added_changed_and_removed_with_a_record(harness, icd_catalog):
    practice, _ = await approved_note(harness, icd_catalog)
    client, admin = harness.client, practice.admin

    facility_id = ok(await client.post(FACILITIES, headers=admin, json=CEDAR))["id"]
    listed = ok(await client.get(FACILITIES, headers=admin))
    kept = {**CEDAR, "id": facility_id, "street_2": None, "state": "IL", "zip_code": "605401234"}
    assert (listed["facilities"], listed["clia_number"]) == ([kept], None)
    assert "32" in listed["place_codes"]
    assert not {"02", "10", "11", "12"} & set(listed["place_codes"])
    ok(await client.put(f"{FACILITIES}/{facility_id}", headers=admin, json={**CEDAR, "npi": None}), 204)
    ok(await client.put("/api/practice/clia", headers=admin, json={"clia_number": "05d1234567"}), 204)
    changed = ok(await client.get(FACILITIES, headers=admin))
    assert (changed["facilities"][0]["npi"], changed["clia_number"]) == (None, "05D1234567")
    ok(await client.delete(f"{FACILITIES}/{facility_id}", headers=admin), 204)
    left = ok(await client.get(FACILITIES, headers=admin))
    assert (left["facilities"], left["clia_number"]) == ([], "05D1234567")
    async with SessionFactory() as db:
        rows = await db.scalars(
            select(Activity.action).where(Activity.practice_id == practice.id, Activity.action.like("facility %"))
        )
        assert sorted(rows.all()) == ["facility added", "facility changed", "facility removed"]
    logged = [(entry["action"], entry["detail"]) for entry in await access_log(harness, admin)]
    assert [entry for entry in logged if entry[0].startswith("facility ") or entry[1] == "clia_number"] == [
        ("facility removed", CEDAR["name"]),
        ("setup saved", "clia_number"),
        ("facility changed", CEDAR["name"]),
        ("facility added", CEDAR["name"]),
    ]


@pytest.mark.parametrize(
    ("changes", "status", "message"),
    [
        ({"place_code": "11"}, 422, "choose a place of service that is a facility"),
        ({"npi": "1234567890"}, 422, "1234567890 is not a valid NPI"),
        ({"state": "ZZ"}, 422, "ZZ is not a US state or territory"),
        ({"zip_code": "60540"}, 422, "the ZIP code needs all nine digits, like 60540-1234"),
        ({"name": "cedar grove NURSING center"}, 409, "cedar grove NURSING center is already in the facility list"),
    ],
)
async def test_a_facility_is_checked_before_it_is_kept(harness, icd_catalog, changes, status, message):
    practice, _ = await approved_note(harness, icd_catalog)
    ok(await harness.client.post(FACILITIES, headers=practice.admin, json=CEDAR))
    refused = await harness.client.post(FACILITIES, headers=practice.admin, json={**CEDAR, "name": "Lake", **changes})
    assert (refused.status_code, refused.json()["message"]) == (status, message)


async def test_only_an_admin_opens_the_facilities(harness, icd_catalog):
    practice, _ = await approved_note(harness, icd_catalog)
    await invite_member(harness, practice, name="Bea Biller", email="biller@lakeside.example.com", role="biller")
    biller = await sign_in(harness.client, "biller@lakeside.example.com", secret_box=practice.secrets)
    assert (await harness.client.get(FACILITIES, headers=biller)).status_code == 403
    assert (await harness.client.post(FACILITIES, headers=biller, json=CEDAR)).status_code == 403


async def test_a_nursing_facility_claim_offers_its_only_facility_and_keeps_the_choice(harness, icd_catalog):
    practice, note_id = await approved_note(harness, icd_catalog)
    await _moved(note_id, "32")
    path = f"/api/notes/{note_id}/claim-details"
    facility_id = ok(await harness.client.post(FACILITIES, headers=practice.admin, json=CEDAR))["id"]

    shown = ok(await harness.client.get(path, headers=practice.admin))
    assert shown["visit"]["needs_facility"] is True
    assert shown["visit"]["needs_admission"] is False
    assert shown["visit"]["suggested_facility"] == facility_id

    chosen = {**DETAILS, "facility_id": facility_id, "admission_date": "2020-01-01"}
    saved = ok(await harness.client.put(path, headers=practice.admin, json=chosen))["details"]
    assert (saved["facility_id"], saved["admission_date"]) == (facility_id, None)

    unknown = await harness.client.put(path, headers=practice.admin, json={**DETAILS, "facility_id": "elsewhere"})
    assert (unknown.status_code, unknown.json()["message"]) == (422, "choose a facility from the list")


async def test_an_admission_after_the_visit_is_refused(harness, icd_catalog):
    practice, note_id = await approved_note(harness, icd_catalog)
    service_date = await _moved(note_id, "21")
    path = f"/api/notes/{note_id}/claim-details"
    late = {**DETAILS, "admission_date": (service_date + timedelta(days=1)).isoformat()}
    refused = await harness.client.put(path, headers=practice.admin, json=late)
    assert (refused.status_code, refused.json()["message"]) == (
        422,
        "the admission date must not fall after the date of service",
    )
    same_day = {**DETAILS, "admission_date": service_date.isoformat()}
    saved = ok(await harness.client.put(path, headers=practice.admin, json=same_day))["details"]
    assert saved["admission_date"] == service_date.isoformat()


async def test_a_referring_provider_is_kept_whole_or_not_at_all(harness, icd_catalog):
    practice, note_id = await approved_note(harness, icd_catalog)
    path = f"/api/notes/{note_id}/claim-details"
    named = {"referring_last": "Hart", "referring_first": "Ben"}
    refused = await harness.client.put(path, headers=practice.admin, json={**DETAILS, **named})
    assert (refused.status_code, refused.json()["message"]) == (422, "the referring provider needs a valid NPI")
    whole = {**named, "referring_npi": "1234567893"}
    saved = ok(await harness.client.put(path, headers=practice.admin, json={**DETAILS, **whole}))["details"]
    assert {key: saved[key] for key in whole} == whole


async def test_a_drug_that_is_not_on_the_claim_is_refused(harness, icd_catalog):
    practice, note_id = await approved_note(harness, icd_catalog)
    drug = {"code": "J1100", "ndc": "00641036725", "quantity": "1", "unit": "ML"}
    refused = await harness.client.put(
        f"/api/notes/{note_id}/claim-details", headers=practice.admin, json={**DETAILS, "drugs": [drug]}
    )
    assert (refused.status_code, refused.json()["message"]) == (422, "name each of this claim's drug codes once")
