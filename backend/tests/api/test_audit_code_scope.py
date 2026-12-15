from __future__ import annotations

import json

from httpx import Response
from sqlalchemy import select

from app.codes.billing_codes import Code
from app.core.db import SessionFactory
from app.models import AccessLog, Note
from app.services.analysis import request_analysis
from app.services.audit_scope import OUTSIDE_CODES, SET_ASIDE, set_aside_outside_codes
from tests.api.audit_helpers import SERVICE_DAY, project_id
from tests.api.quality_helpers import read_as
from tests.builders import Harness, Practice, marisol_report, patient_named, practice_with_provider, read_next_note
from tests.fakes import NOTE_TEXT, text_pdf

BODIES = {
    "outside": f"{NOTE_TEXT} CPT coded: 99309",
    "inside": f"{NOTE_TEXT} CPT coded: 99310",
    "unstated": NOTE_TEXT,
}
NAMES = {key: f"{SERVICE_DAY} - {patient_named(index)} - Visit {index}.pdf" for index, key in enumerate(BODIES, 1)}


async def upload_without_codes(harness: Harness, practice: Practice, project: str) -> Response:
    return await harness.client.post(
        "/api/uploads",
        headers=practice.admin,
        data={
            "service_date": SERVICE_DAY,
            "place_code": "11",
            "visit_type": "Established patient",
            "project_id": project,
            "details": json.dumps([{"billed": ""} for _ in BODIES]),
        },
        files=[("files", (NAMES[key], text_pdf(body), "application/pdf")) for key, body in BODIES.items()],
    )


async def read_all(harness: Harness, icd_catalog) -> None:
    for index in range(1, len(BODIES) + 1):
        await read_next_note(harness, icd_catalog, read_as(marisol_report(), patient_named(index)))


async def notes_by_key() -> dict[str, Note]:
    async with SessionFactory() as db:
        found = {note.file_name: note for note in (await db.scalars(select(Note))).all()}
    return {key: found[name] for key, name in NAMES.items()}


async def set_aside_project(harness: Harness, icd_catalog) -> tuple[Practice, str, dict[str, Note]]:
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice, codes=["99310"])
    uploaded = await upload_without_codes(harness, practice, project)
    assert uploaded.status_code == 200, uploaded.text
    assert (sorted(uploaded.json()["accepted"]), uploaded.json()["outside_codes"]) == (sorted(NAMES.values()), [])
    await read_all(harness, icd_catalog)
    return practice, project, await notes_by_key()


async def test_a_note_without_codes_whose_written_code_is_outside_the_project_is_set_aside_after_the_read(
    harness, icd_catalog
):
    practice, project, notes = await set_aside_project(harness, icd_catalog)

    outside = notes["outside"]
    assert (outside.status, outside.status_before_void, outside.voided_by) == ("voided", "ready", None)
    assert (outside.void_reason, outside.lane) == (OUTSIDE_CODES, None)
    assert {notes[key].status for key in ("inside", "unstated")} == {"ready"}
    detail = (await harness.client.get(f"/api/audits/{project}", headers=practice.admin)).json()
    assert (detail["outside_codes"], detail["figures"]["total"], detail["figures"]["read"]) == (1, 2, 2)
    note = (await harness.client.get(f"/api/notes/{outside.id}", headers=practice.admin)).json()
    assert (note["note"]["voided"]["by"], note["note"]["voided"]["reason"]) == ("Bodha", OUTSIDE_CODES)
    rows = note["history"]["changes"]
    changes = [(row["old"], row["new"], row["reason"], row["by"]) for row in rows if row["field"] == "status"]
    assert changes == [("reading", "voided", OUTSIDE_CODES, None)]
    async with SessionFactory() as db:
        logged = (
            await db.execute(select(AccessLog.actor_kind, AccessLog.note_id).where(AccessLog.action == SET_ASIDE))
        ).all()
    assert logged == [("system", outside.id)]


async def test_an_admin_restores_a_note_set_aside_outside_the_codes_into_the_review_lanes(harness, icd_catalog):
    practice, project, notes = await set_aside_project(harness, icd_catalog)
    path = f"/api/notes/{notes['outside'].id}/restore"

    restored = await harness.client.post(path, headers=practice.admin, json={"reason": "audit this visit too"})

    assert restored.json() == {"status": "ready"}
    note = (await notes_by_key())["outside"]
    assert (note.status, note.voided_at, note.lane is not None) == ("ready", None, True)
    detail = (await harness.client.get(f"/api/audits/{project}", headers=practice.admin)).json()
    assert (detail["outside_codes"], detail["figures"]["total"]) == (0, 3)


async def test_a_restored_note_read_again_and_a_note_not_being_read_are_never_set_aside(harness, icd_catalog):
    practice, _, notes = await set_aside_project(harness, icd_catalog)
    outside = notes["outside"].id
    await harness.client.post(f"/api/notes/{outside}/restore", headers=practice.admin, json={"reason": "audit it"})
    async with SessionFactory() as db:
        note = await db.get_one(Note, outside)
        note.status = "queued"
        await request_analysis(db, note, reason="restored")
        await db.commit()

    await read_next_note(harness, icd_catalog, read_as(marisol_report(), patient_named(1)))

    assert (await notes_by_key())["outside"].status == "ready"
    async with SessionFactory() as db:
        audited = await db.get_one(Note, notes["inside"].id)
        audited.status = "audited"
        assert await set_aside_outside_codes(db, audited, (Code("99309", "CPT"),)) is False
        await db.rollback()


async def test_a_project_of_every_visit_keeps_a_note_whatever_code_it_is_written_with(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    assert (await upload_without_codes(harness, practice, project)).status_code == 200

    await read_all(harness, icd_catalog)

    assert {note.status for note in (await notes_by_key()).values()} == {"ready"}
    detail = (await harness.client.get(f"/api/audits/{project}", headers=practice.admin)).json()
    assert (detail["outside_codes"], detail["figures"]["total"]) == (0, 3)
