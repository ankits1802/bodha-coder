from __future__ import annotations

import logging

import pytest
from sqlalchemy import select, update

from app.core.db import SessionFactory
from app.models import Note, NoteChange, PracticeMembership
from app.models import Practice as PracticeRow
from app.services.assignment import ASSIGNEE_FIELD
from app.services.assignment_release import release_notes_of_people_gone
from app.services.auto_assignment import NOT_A_CODER, SETUP_KEY
from tests.api.audit_helpers import project_id, read_audit_note, stored_note
from tests.api.return_helpers import matching_report_with_critical_risk
from tests.api.review_helpers import REVIEW_SETTINGS, access_rows, review_settings
from tests.batches import note_ids_by_file
from tests.builders import Harness, Practice, invite_member, practice_with_provider, read_next_note, upload_note
from tests.fakes import NOTE_TEXT, text_pdf

AVERY = {"name": "Avery Lane", "email": "avery@lakeside.example.com", "role": "coder"}
BLAKE = {"name": "Blake Moss", "email": "blake@lakeside.example.com", "role": "coder"}
CASEY = {"name": "Casey Ito", "email": "casey@lakeside.example.com", "role": "cdi"}


def _file(day: str) -> str:
    return f"{day} - REYES MARISOL - 99215 - Progress.pdf"


async def _read(harness: Harness, icd_catalog, practice: Practice, day: str, report=None) -> str:
    uploaded = await upload_note(harness, practice, file_name=_file(day), day=day, body=f"{NOTE_TEXT} {day}")
    assert uploaded.status_code == 200, uploaded.text
    await read_next_note(harness, icd_catalog, report)
    return (await note_ids_by_file(harness, practice))[_file(day)]


async def _assignee(harness: Harness, practice: Practice, note_id: str) -> str | None:
    detail = (await harness.client.get(f"/api/notes/{note_id}", headers=practice.admin)).json()
    return detail["note"]["assignee_name"]


async def _team(harness: Harness) -> tuple[Practice, dict[str, str]]:
    practice = await practice_with_provider(harness)
    people = {person["name"]: await invite_member(harness, practice, **person) for person in (BLAKE, AVERY, CASEY)}
    return practice, people


async def test_notes_stay_unassigned_until_an_admin_turns_it_on(harness, icd_catalog):
    practice, _ = await _team(harness)

    note_id = await _read(harness, icd_catalog, practice, "2026-11-24")

    setup = (await harness.client.get("/api/practice/setup", headers=practice.admin)).json()
    assert (setup["review"]["auto_assign"], setup["review"]["auto_assign_coders"]) == (False, [])
    assert await _assignee(harness, practice, note_id) is None


async def test_each_new_note_goes_to_the_active_coder_with_the_fewest_open_notes(harness, icd_catalog):
    practice, people = await _team(harness)
    setup = (await harness.client.get("/api/practice/setup", headers=practice.admin)).json()
    assert setup["coders"] == [
        {"id": people["Avery Lane"], "name": "Avery Lane"},
        {"id": people["Blake Moss"], "name": "Blake Moss"},
    ]
    assert (await review_settings(harness, practice, auto_assign=True)).status_code == 200

    first = await _read(harness, icd_catalog, practice, "2026-11-24")
    second = await _read(harness, icd_catalog, practice, "2026-11-23")
    third = await _read(harness, icd_catalog, practice, "2026-11-22")

    assert [await _assignee(harness, practice, note) for note in (first, second, third)] == [
        "Avery Lane",
        "Blake Moss",
        "Avery Lane",
    ]


async def test_an_automatic_assignment_is_in_the_history_and_the_access_log_as_bodha(harness, icd_catalog):
    practice, people = await _team(harness)
    await review_settings(harness, practice, auto_assign=True)

    note_id = await _read(harness, icd_catalog, practice, "2026-11-24")

    detail = (await harness.client.get(f"/api/notes/{note_id}", headers=practice.admin)).json()
    assert [(row["field"], row["old"], row["new"], row["by"]) for row in detail["history"]["changes"]] == [
        ("assignee", None, "Avery Lane", None)
    ]
    async with SessionFactory() as db:
        [change] = (await db.scalars(select(NoteChange).where(NoteChange.note_id == note_id))).all()
    assert (change.actor_id, change.new_value) == (None, people["Avery Lane"])
    rows = await access_rows(harness, practice)
    assert ("Bodha", "assigned", "to Avery Lane") in [
        (row["actor"], row["action"], row["detail"]) for row in rows if row["note_id"] == note_id
    ]


async def test_a_note_someone_assigned_or_unassigned_by_hand_is_never_assigned_again(harness, icd_catalog):
    practice, people = await _team(harness)
    note_id = await _read(harness, icd_catalog, practice, "2026-11-24")
    for user_id in (people["Blake Moss"], None):
        body = {"note_ids": [note_id], "user_id": user_id}
        assert (await harness.client.post("/api/notes/assign", headers=practice.admin, json=body)).status_code == 200
    await review_settings(harness, practice, auto_assign=True)

    replaced = await harness.client.post(
        f"/api/notes/{note_id}/document",
        headers=practice.admin,
        files={"file": ("visit.pdf", text_pdf(f"{NOTE_TEXT} Corrected."), "application/pdf")},
    )
    assert replaced.status_code == 200, replaced.text
    await read_next_note(harness, icd_catalog)

    assert await _assignee(harness, practice, note_id) is None


async def test_a_note_for_compliance_is_left_for_compliance(harness, icd_catalog):
    practice, _ = await _team(harness)
    await review_settings(harness, practice, auto_assign=True)

    note_id = await _read(harness, icd_catalog, practice, "2026-11-24", matching_report_with_critical_risk())

    note = (await harness.client.get(f"/api/notes/{note_id}", headers=practice.admin)).json()["note"]
    assert (note["lane"], note["assignee_name"]) == ("compliance", None)


async def test_only_the_chosen_coders_get_notes_and_only_coders_can_be_chosen(harness, icd_catalog):
    practice, people = await _team(harness)

    saved = await review_settings(harness, practice, auto_assign=True, auto_assign_coders=[people["Blake Moss"]])
    refused = await review_settings(harness, practice, auto_assign=True, auto_assign_coders=[people["Casey Ito"]])

    assert saved.json() == {**REVIEW_SETTINGS, "auto_assign": True, "auto_assign_coders": [people["Blake Moss"]]}
    assert (refused.status_code, refused.json()["message"]) == (422, NOT_A_CODER)
    note_id = await _read(harness, icd_catalog, practice, "2026-11-24")
    assert await _assignee(harness, practice, note_id) == "Blake Moss"


async def test_a_bulk_audit_note_is_assigned_counting_only_the_open_notes_of_its_project(harness, icd_catalog):
    practice, people = await _team(harness)
    await review_settings(harness, practice, auto_assign=True)
    first = await _read(harness, icd_catalog, practice, "2026-11-24")
    assert await _assignee(harness, practice, first) == "Avery Lane"

    audited = await read_audit_note(harness, practice, icd_catalog, await project_id(harness, practice), 1)

    assert (await stored_note(audited)).assigned_to == people["Avery Lane"]
    second = await _read(harness, icd_catalog, practice, "2026-11-23")
    assert await _assignee(harness, practice, second) == "Blake Moss"


async def test_a_bulk_audit_note_stays_unassigned_while_automatic_assignment_is_off(harness, icd_catalog):
    practice, people = await _team(harness)

    audited = await read_audit_note(harness, practice, icd_catalog, await project_id(harness, practice), 1)

    assert (await stored_note(audited)).assigned_to is None
    async with SessionFactory() as db:
        changes = select(NoteChange).where(NoteChange.note_id == audited, NoteChange.field == ASSIGNEE_FIELD)
        assert (await db.scalars(changes)).all() == []
    by_hand = {"note_ids": [audited], "user_id": people["Avery Lane"]}
    assert (await harness.client.post("/api/notes/assign", headers=practice.admin, json=by_hand)).status_code == 200
    assert (await stored_note(audited)).assigned_to == people["Avery Lane"]


async def test_a_coder_whose_notes_were_approved_takes_the_next_note_before_a_coder_never_given_one(
    harness, icd_catalog
):
    practice, _ = await _team(harness)
    await review_settings(harness, practice, auto_assign=True)
    first = await _read(harness, icd_catalog, practice, "2026-11-24")
    assert await _assignee(harness, practice, first) == "Avery Lane"
    async with SessionFactory() as db:
        await db.execute(update(Note).where(Note.id == first).values(status="approved"))
        await db.commit()

    second = await _read(harness, icd_catalog, practice, "2026-11-23")

    assert await _assignee(harness, practice, second) == "Avery Lane"


@pytest.mark.parametrize(
    ("stored", "kinds"),
    [
        ({"version": 9, "on": True, "coders": []}, "(dict)"),
        (["on"], "(list)"),
        ({"version": 1, "on": "yes", "coders": {}}, "(on str, coders dict)"),
    ],
    ids=["unknown-version", "not-a-mapping", "unreadable"],
)
async def test_a_stored_setting_bodha_cannot_read_leaves_assignment_off_and_every_read_kept(
    harness, icd_catalog, caplog, stored, kinds
):
    practice, _ = await _team(harness)
    async with SessionFactory() as db:
        row = await db.get_one(PracticeRow, practice.id)
        row.setup = {**row.setup, SETUP_KEY: stored}
        await db.commit()

    with caplog.at_level(logging.WARNING, logger="bodha.assignment"):
        note_id = await _read(harness, icd_catalog, practice, "2026-11-24")

    detail = (await harness.client.get(f"/api/notes/{note_id}", headers=practice.admin)).json()["note"]
    assert (detail["status"], detail["assignee_name"]) == ("ready", None)
    assert "automatic assignment settings" in caplog.text and kinds in caplog.text
    setup = await harness.client.get("/api/practice/setup", headers=practice.admin)
    assert (setup.status_code, setup.json()["review"]["auto_assign"]) == (200, False)


async def test_the_open_notes_of_a_coder_who_left_go_to_another_coder(harness, icd_catalog):
    practice, people = await _team(harness)
    turned = await review_settings(harness, practice, auto_assign=True)
    assert turned.status_code == 200, turned.text
    note_id = await _read(harness, icd_catalog, practice, "2026-11-24")
    assert await _assignee(harness, practice, note_id) == "Avery Lane"
    async with SessionFactory() as db:
        assert await release_notes_of_people_gone(db) == 0
        gone = update(PracticeMembership).where(PracticeMembership.user_id == people["Avery Lane"])
        await db.execute(gone.values(status="blocked"))
        await db.commit()

        assert await release_notes_of_people_gone(db) == 1
        assert await release_notes_of_people_gone(db) == 0

    assert await _assignee(harness, practice, note_id) == "Blake Moss"
    async with SessionFactory() as db:
        query = select(NoteChange.old_value, NoteChange.new_value).where(NoteChange.field == ASSIGNEE_FIELD)
        steps = (await db.execute(query.order_by(NoteChange.created_at, NoteChange.id))).tuples().all()
    avery, blake = people["Avery Lane"], people["Blake Moss"]
    assert steps == [(None, avery), (avery, None), (None, blake)]


async def test_a_note_given_by_hand_to_someone_who_left_waits_unassigned_and_can_be_taken(harness, icd_catalog):
    practice, people = await _team(harness)
    note_id = await _read(harness, icd_catalog, practice, "2026-11-24")
    given = {"note_ids": [note_id], "user_id": people["Casey Ito"]}
    assert (await harness.client.post("/api/notes/assign", headers=practice.admin, json=given)).status_code == 200
    async with SessionFactory() as db:
        gone = update(PracticeMembership).where(PracticeMembership.user_id == people["Casey Ito"])
        await db.execute(gone.values(status="blocked"))
        await db.commit()
        assert await release_notes_of_people_gone(db) == 1

    unassigned = await harness.client.get("/api/notes", headers=practice.admin, params={"assigned": "none"})
    assert [row["id"] for row in unassigned.json()["items"]] == [note_id]
