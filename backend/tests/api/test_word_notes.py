from __future__ import annotations

import hashlib
import json

from sqlalchemy import select

from app.adapters.object_store import word_original_key
from app.core.db import SessionFactory
from app.models import CodeSet, Note
from tests.builders import marisol_report, practice_with_provider, read_next_note, reviewed_note
from tests.word_documents import LEGACY_DOC, VISIT_DOCX_BLOCKS, docx_bytes

WORD_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
WORD_NAME = "2026-11-24 - REYES MARISOL - 99214 - Visit.docx"
VISIT_DOCX = docx_bytes(VISIT_DOCX_BLOCKS)


def _word_part(name: str, data: bytes) -> tuple[str, tuple[str, bytes, str]]:
    return ("files", (name, data, WORD_TYPE))


async def _upload(harness, practice, name: str, data: bytes):
    return await harness.client.post(
        "/api/uploads",
        headers=practice.admin,
        data={
            "provider_id": practice.provider_id,
            "service_date": "2026-11-24",
            "place_code": "11",
            "visit_type": "Established patient",
            "details": json.dumps([{"billed": "99214"}]),
        },
        files=[_word_part(name, data)],
    )


async def test_an_uploaded_word_note_is_read_as_a_pdf_and_its_original_is_kept(harness, file_model):
    practice = await practice_with_provider(harness)
    file_model.answers[WORD_NAME] = {"patient": {"name": "Marisol Reyes", "quote": "REYES, MARISOL"}}

    uploaded = await _upload(harness, practice, WORD_NAME, VISIT_DOCX)

    assert uploaded.status_code == 200, uploaded.text
    assert uploaded.json()["accepted"] == [WORD_NAME]
    async with SessionFactory() as db:
        note = await db.scalar(select(Note).where(Note.practice_id == practice.id))
        billed = await db.scalar(select(CodeSet).where(CodeSet.note_id == note.id))
    stored = harness.store.objects[note.file_key]
    assert (note.file_name, note.patient_name) == (WORD_NAME, "Marisol Reyes")
    assert file_model.names == [WORD_NAME]
    assert note.file_key.endswith("/document.pdf") and stored.startswith(b"%PDF")
    assert (note.file_sha256, note.file_bytes) == (hashlib.sha256(stored).hexdigest(), len(stored))
    assert harness.store.objects[word_original_key(note.file_key)] == VISIT_DOCX
    assert [code["code"] for code in billed.codes] == ["99214"]

    again = await _upload(harness, practice, "copy.docx", VISIT_DOCX)
    assert again.status_code == 200, again.text
    assert (again.json()["accepted"], again.json()["duplicates"]) == ([], ["copy.docx"])


async def test_the_model_reads_the_text_of_the_word_note(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    assert (await _upload(harness, practice, WORD_NAME, VISIT_DOCX)).status_code == 200

    reviewer = await read_next_note(harness, icd_catalog, marisol_report())

    sent = reviewer.calls[-1]
    assert "Continue lisinopril 10 mg daily." in sent.note_text
    assert "Blood pressure" in sent.note_text and "128/82" in sent.note_text
    assert sent.pdf is not None and sent.pdf.startswith(b"%PDF")


async def test_a_word_note_is_previewed_from_its_first_page(harness):
    practice = await practice_with_provider(harness)

    response = await harness.client.post(
        "/api/uploads/preview", headers=practice.admin, files=[_word_part("visit.docx", VISIT_DOCX)]
    )

    assert response.status_code == 200, response.text
    [row] = response.json()
    assert (row["file_name"], row["provider_id"], row["service_date"]) == (
        "visit.docx",
        practice.provider_id,
        "2026-11-24",
    )


async def test_an_older_word_file_is_refused_with_what_to_do(harness):
    practice = await practice_with_provider(harness)

    previewed = await harness.client.post(
        "/api/uploads/preview",
        headers=practice.admin,
        files=[("files", ("visit.doc", LEGACY_DOC, "application/msword"))],
    )
    uploaded = await _upload(harness, practice, "visit.doc", LEGACY_DOC)

    message = "visit.doc is an older Office file such as .doc; save it as .docx or PDF"
    assert (previewed.status_code, previewed.json()["message"]) == (422, message)
    assert (uploaded.status_code, uploaded.json()["message"]) == (422, message)
    async with SessionFactory() as db:
        assert await db.scalar(select(Note.id).where(Note.practice_id == practice.id)) is None


async def test_an_amended_word_note_replaces_the_document_and_keeps_its_original(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    amended = docx_bytes(["Amended after review.", *VISIT_DOCX_BLOCKS])

    replaced = await harness.client.post(
        f"/api/notes/{note_id}/document", headers=practice.admin, files={"file": ("amended.docx", amended, WORD_TYPE)}
    )

    assert replaced.status_code == 200, replaced.text
    revision_key = f"practices/{practice.id}/notes/{note_id}/document-r2.pdf"
    async with SessionFactory() as db:
        note = await db.get_one(Note, note_id)
    assert (note.file_key, note.file_name) == (revision_key, "amended.docx")
    assert harness.store.objects[revision_key].startswith(b"%PDF")
    assert harness.store.objects[f"practices/{practice.id}/notes/{note_id}/document-r2.docx"] == amended
