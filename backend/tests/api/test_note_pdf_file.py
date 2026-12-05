from tests.api.review_helpers import access_rows
from tests.builders import practice_with_provider, reviewed_note
from tests.fakes import NOTE_TEXT, text_pdf

AMENDED = "Amended after review. " + NOTE_TEXT


def _file_path(note_id: str) -> str:
    return f"/api/notes/{note_id}/document/file"


async def test_the_note_pdf_is_served_inline_and_never_stored(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)

    response = await harness.client.get(_file_path(note_id), headers=practice.admin)

    assert response.status_code == 200, response.text
    assert response.content == text_pdf(NOTE_TEXT)
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["cache-control"] == "no-store, private"
    assert response.headers["content-disposition"] == f'inline; filename="bodha-note-{note_id[:8]}.pdf"'


async def test_a_replaced_pdf_serves_the_current_file(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    amended = text_pdf(AMENDED)
    replaced = await harness.client.post(
        f"/api/notes/{note_id}/document",
        headers=practice.admin,
        files={"file": ("amended.pdf", amended, "application/pdf")},
    )
    assert replaced.status_code == 200, replaced.text

    response = await harness.client.get(_file_path(note_id), headers=practice.admin)

    assert response.status_code == 200, response.text
    assert response.content == amended


async def test_another_practice_cannot_read_the_pdf(harness, icd_catalog):
    _, note_id = await reviewed_note(harness, icd_catalog)
    other = await practice_with_provider(harness, name="Hillcrest", admin_email="admin@hillcrest.example.com")

    response = await harness.client.get(_file_path(note_id), headers=other.admin)

    assert response.status_code == 404
    assert response.content != text_pdf(NOTE_TEXT)


async def test_reading_the_pdf_is_written_to_the_access_log(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    before = [row for row in await access_rows(harness, practice) if row["action"] == "opened PDF"]

    await harness.client.get(_file_path(note_id), headers=practice.admin)

    after = [row for row in await access_rows(harness, practice) if row["action"] == "opened PDF"]
    assert [row["note_id"] for row in after] == [note_id] * (len(before) + 1)


async def test_other_api_answers_keep_no_store(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)

    response = await harness.client.get(f"/api/notes/{note_id}", headers=practice.admin)

    assert response.headers["cache-control"] == "no-store"
