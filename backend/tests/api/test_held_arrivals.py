from __future__ import annotations

import hashlib

import pytest
from sqlalchemy import select

from app.core.db import SessionFactory
from app.main import app
from app.models import Note, SourceFile
from app.models.file_reads import FileRead
from app.services import auto_approval
from app.services.auto_approval import auto_approve_eligible
from app.services.ehr_documents import NOTE_NAME as EHR_NOTE_NAME
from app.services.ehr_pull import poll_ehr_connections
from tests.api import ehr_helpers, email_intake_helpers, intake_helpers
from tests.api.quality_helpers import matching_report, read_note, seed_audit, user_id
from tests.builders import practice_with_provider, reviewed_note
from tests.fakes import FakeListingStore
from tests.file_fakes import FakeFileModel
from tests.sources import ANA, BEN, CLINIC_PDF, held_and_read, pages_pdf, split_next

ADMIN_EMAIL = "admin@lakeside.example.com"
SEVERAL = {"notes": "several"}
FILE = "clinic day.pdf"


async def _held(practice_id: str) -> list[tuple[str, str, int]]:
    async with SessionFactory() as db:
        rows = await db.scalars(select(SourceFile).where(SourceFile.practice_id == practice_id))
        return [(row.channel, row.state, row.pages) for row in rows.all()]


async def _notes(practice_id: str) -> list[str]:
    async with SessionFactory() as db:
        return list((await db.scalars(select(Note.id).where(Note.practice_id == practice_id))).all())


async def test_a_file_of_several_notes_in_a_watched_folder_waits_to_be_split_once(harness):
    practice = await practice_with_provider(harness)
    assert (await intake_helpers.turn_on(harness, practice)).status_code == 200
    store, model = FakeListingStore(), FakeFileModel({FILE: SEVERAL})
    dropped = f"practices/{practice.id}/inbox/varga/2026-11-20/{FILE}"
    store.objects[dropped] = CLINIC_PDF

    assert await intake_helpers.poll(store, model) == 0
    store.objects[dropped] = CLINIC_PDF
    assert await intake_helpers.poll(store, model) == 0

    assert await _held(practice.id) == [("folder", "reading", 4)]
    assert await _notes(practice.id) == []
    assert dropped not in store.objects
    listed = (await harness.client.get("/api/sources", headers=practice.admin)).json()
    assert [row["state"] for row in listed] == ["reading"]


async def test_a_mailed_file_of_several_notes_waits_and_the_other_attachment_becomes_a_note(harness, intake_domain):
    practice, address = await email_intake_helpers.ready(harness)
    single = (email_intake_helpers.PAGE_ONE, email_intake_helpers.NOTE_NAME)
    store = FakeListingStore()
    email_intake_helpers.arrive(
        store, "m-several", address, email_intake_helpers.mail(files=((CLINIC_PDF, FILE), single))
    )
    model = FakeFileModel({FILE: SEVERAL, email_intake_helpers.NOTE_NAME: email_intake_helpers.PLACED})

    await email_intake_helpers.poll(store, model)

    assert await _held(practice.id) == [("email", "reading", 4)]
    assert len(await _notes(practice.id)) == 1
    [message] = await email_intake_helpers.messages(harness, practice)
    assert sorted(file["outcome"] for file in message["files"]) == ["accepted", "held"]


async def test_a_chart_document_of_several_notes_waits_and_is_not_a_note(harness, ehr):
    practice = await ehr_helpers.connected(harness)
    ehr_helpers.one_note(ehr)
    ehr.binaries["Binary/b1"] = (CLINIC_PDF, "application/pdf")
    fields = email_intake_helpers.reader(FakeFileModel({EHR_NOTE_NAME: SEVERAL}))

    async with SessionFactory() as db:
        await poll_ehr_connections(db, harness.store, app.state.outbound, ehr_helpers.NOW, fields=fields)

    assert await _held(practice.id) == [("ehr", "reading", 4)]
    assert await _notes(practice.id) == []
    [document] = await ehr_helpers.documents(harness, practice)
    assert document["outcome"] == "held"


async def test_a_note_is_never_replaced_by_a_file_of_several_notes(harness, icd_catalog, file_model):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    file_model.answers[FILE] = SEVERAL

    refused = await harness.client.post(
        f"/api/notes/{note_id}/document",
        headers=practice.admin,
        files={"file": (FILE, CLINIC_PDF, "application/pdf")},
    )

    assert refused.status_code == 422, refused.text
    assert refused.json()["message"] == f"{FILE} holds several notes; add it on Upload notes to split it"


@pytest.mark.parametrize(("notes", "eligible"), [("one", True), ("several", False)])
async def test_bodha_never_approves_a_note_whose_file_reads_as_several(
    harness, icd_catalog, monkeypatch, notes, eligible
):
    practice = await practice_with_provider(harness)
    note_id = await read_note(harness, practice, icd_catalog, 1, matching_report())
    await seed_audit(note_id, await user_id(ADMIN_EMAIL), ["match"] * 35)
    switched = await harness.client.put(
        f"/api/quality/providers/{practice.provider_id}/auto-approve", headers=practice.admin, json={"on": True}
    )
    assert switched.status_code == 200, switched.text
    monkeypatch.setattr(auto_approval, "held_for_quality_check", lambda note_id: False)

    async with SessionFactory() as db:
        note = await db.get_one(Note, note_id)
        db.add(_file_read(note, notes))
        await db.flush()
        assert await auto_approve_eligible(db, note) is eligible


def _file_read(note: Note, notes: str) -> FileRead:
    return FileRead(
        practice_id=note.practice_id,
        file_sha256=note.file_sha256,
        request_sha256=hashlib.sha256(notes.encode()).hexdigest(),
        prompt_version="test",
        model="fake-gemini",
        input_tokens=1,
        output_tokens=1,
        answer={"notes": notes},
    )


async def test_the_people_who_keep_notes_are_told_once_that_files_wait_to_be_split(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    assert (await intake_helpers.turn_on(harness, practice)).status_code == 200
    store, folder = FakeListingStore(), f"practices/{practice.id}/inbox/varga/2026-11-20/"
    for name, data in (("one.pdf", CLINIC_PDF), ("two.pdf", pages_pdf([ANA, BEN]))):
        store.objects[f"{folder}{name}"] = data
    await intake_helpers.poll(store, FakeFileModel({"one.pdf": SEVERAL, "two.pdf": SEVERAL}))
    harness.store.objects.update(store.objects)

    assert await split_next(harness, icd_catalog) is True
    assert await split_next(harness, icd_catalog) is True

    listed = (await harness.client.get("/api/inbox", headers=practice.admin)).json()
    assert [(item["kind"], item["note_id"], item["payload"]) for item in listed["items"]] == [
        ("files_to_split", None, {})
    ]


async def test_a_file_someone_uploaded_to_split_tells_nobody(harness, icd_catalog):
    practice = await practice_with_provider(harness)

    await held_and_read(harness, icd_catalog, practice.admin)

    assert (await harness.client.get("/api/inbox", headers=practice.admin)).json()["items"] == []
