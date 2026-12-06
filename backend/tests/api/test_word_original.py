from __future__ import annotations

import json

from sqlalchemy import select

from app.core.db import SessionFactory
from app.models import Note
from app.services.note_view import NO_WORD_FILE, WORD_FILE_OPENED
from tests.api.review_helpers import access_rows, note_detail
from tests.builders import Practice, practice_with_provider, reviewed_note
from tests.fakes import text_pdf
from tests.word_documents import VISIT_DOCX_BLOCKS, docx_bytes

WORD_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
VISIT_DOCX = docx_bytes(VISIT_DOCX_BLOCKS)


def _original_path(note_id: str) -> str:
    return f"/api/notes/{note_id}/document/original"


async def _word_note(harness) -> tuple[Practice, str]:
    practice = await practice_with_provider(harness)
    uploaded = await harness.client.post(
        "/api/uploads",
        headers=practice.admin,
        data={
            "provider_id": practice.provider_id,
            "service_date": "2026-11-24",
            "place_code": "11",
            "visit_type": "Established patient",
            "details": json.dumps([{"billed": None}]),
        },
        files=[("files", ("2026-11-24 - REYES MARISOL - 99214 - Visit.docx", VISIT_DOCX, WORD_TYPE))],
    )
    assert uploaded.status_code == 200, uploaded.text
    async with SessionFactory() as db:
        return practice, await db.scalar(select(Note.id).where(Note.practice_id == practice.id))


async def _opened(harness, practice: Practice) -> list[str]:
    return [row["note_id"] for row in await access_rows(harness, practice) if row["action"] == WORD_FILE_OPENED]


async def test_a_word_note_offers_its_original_as_a_download_that_is_never_stored(harness):
    practice, note_id = await _word_note(harness)
    assert (await note_detail(harness, practice, note_id))["note"]["word_original"] is True

    response = await harness.client.get(_original_path(note_id), headers=practice.admin)

    assert response.status_code == 200, response.text
    assert response.content == VISIT_DOCX
    assert response.headers["content-type"] == WORD_TYPE
    assert response.headers["cache-control"] == "no-store, private"
    expected = f'attachment; filename="bodha-note-{note_id[:8]}-original.docx"'
    assert response.headers["content-disposition"] == expected
    assert "REYES" not in response.headers["content-disposition"]
    assert await _opened(harness, practice) == [note_id]


async def test_a_pdf_note_has_no_original_word_file_and_nothing_is_logged(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    assert (await note_detail(harness, practice, note_id))["note"]["word_original"] is False

    response = await harness.client.get(_original_path(note_id), headers=practice.admin)

    assert (response.status_code, response.json()["message"]) == (404, NO_WORD_FILE)
    assert await _opened(harness, practice) == []


async def test_the_original_follows_the_current_document(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    amended = docx_bytes(["Amended after review.", *VISIT_DOCX_BLOCKS])
    path = f"/api/notes/{note_id}/document"

    as_word = await harness.client.post(
        path, headers=practice.admin, files={"file": ("amended.docx", amended, WORD_TYPE)}
    )
    word = await note_detail(harness, practice, note_id)
    served = await harness.client.get(_original_path(note_id), headers=practice.admin)
    as_pdf = await harness.client.post(
        path, headers=practice.admin, files={"file": ("again.pdf", text_pdf("Second amendment."), "application/pdf")}
    )

    assert (as_word.status_code, as_pdf.status_code) == (200, 200), as_pdf.text
    assert (word["note"]["word_original"], served.content) == (True, amended)
    assert (await note_detail(harness, practice, note_id))["note"]["word_original"] is False
    assert (await harness.client.get(_original_path(note_id), headers=practice.admin)).status_code == 404


async def test_another_practice_cannot_read_the_original(harness):
    _, note_id = await _word_note(harness)
    other = await practice_with_provider(harness, name="Hillcrest", admin_email="admin@hillcrest.example.com")

    response = await harness.client.get(_original_path(note_id), headers=other.admin)

    assert response.status_code == 404
    assert response.content != VISIT_DOCX
