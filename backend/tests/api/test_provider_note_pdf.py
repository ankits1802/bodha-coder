from tests.api.membership_helpers import access_log
from tests.api.provider_account_helpers import ask_questions, provider_account, second_provider
from tests.api.review_helpers import read_note_for
from tests.builders import reviewed_note
from tests.fakes import NOTE_TEXT, text_pdf

JONAH = "2026-11-25 - PIKE JONAH - 99215 - Progress.pdf"
OPENED_PDF = "opened PDF"


def _file_path(note_id: str) -> str:
    return f"/api/my-notes/notes/{note_id}/document/file"


async def _opened_pdf_rows(harness, practice) -> list[dict]:
    return [entry for entry in await access_log(harness, practice.admin) if entry["action"] == OPENED_PDF]


async def test_a_provider_reads_the_pdf_of_their_own_note_inline_and_the_read_is_logged(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    provider = await provider_account(harness, practice)
    await ask_questions(harness, practice, note_id)

    response = await harness.client.get(_file_path(note_id), headers=provider)

    assert response.status_code == 200, response.text
    assert response.content == text_pdf(NOTE_TEXT)
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["cache-control"] == "no-store, private"
    assert response.headers["content-disposition"] == f'inline; filename="bodha-note-{note_id[:8]}.pdf"'
    [row] = await _opened_pdf_rows(harness, practice)
    assert (row["actor_kind"], row["actor"], row["note_id"]) == ("provider", "Elena Varga", note_id)
    assert "signed in to Bodha Assure" in row["detail"]


async def test_another_providers_note_answers_not_found_and_logs_nothing(harness, icd_catalog):
    practice, mine = await reviewed_note(harness, icd_catalog)
    other = await second_provider(harness, practice)
    theirs = await read_note_for(harness, icd_catalog, other, JONAH)
    await ask_questions(harness, practice, mine)
    await ask_questions(harness, practice, theirs)
    provider = await provider_account(harness, practice)

    response = await harness.client.get(_file_path(theirs), headers=provider)

    assert response.status_code == 404
    assert response.headers["content-type"] != "application/pdf"
    assert await _opened_pdf_rows(harness, practice) == []


async def test_a_note_with_nothing_open_for_the_provider_answers_not_found(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    provider = await provider_account(harness, practice)

    never_asked = await harness.client.get(_file_path(note_id), headers=provider)
    await ask_questions(harness, practice, note_id)
    cancelled = await harness.client.post(f"/api/notes/{note_id}/cancel-request", headers=practice.admin)
    assert cancelled.status_code == 200, cancelled.text
    after_cancel = await harness.client.get(_file_path(note_id), headers=provider)

    assert (never_asked.status_code, after_cancel.status_code) == (404, 404)
    assert await _opened_pdf_rows(harness, practice) == []


async def test_a_staff_session_cannot_use_the_provider_route(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    await ask_questions(harness, practice, note_id)

    response = await harness.client.get(_file_path(note_id), headers=practice.admin)

    assert response.status_code == 403
    assert await _opened_pdf_rows(harness, practice) == []


def _words_path(note_id: str) -> str:
    return f"/api/my-notes/notes/{note_id}/document/words"


async def test_a_provider_asks_for_the_scanned_words_of_their_own_note_only(harness, icd_catalog):
    practice, mine = await reviewed_note(harness, icd_catalog)
    other = await second_provider(harness, practice)
    theirs = await read_note_for(harness, icd_catalog, other, JONAH)
    await ask_questions(harness, practice, mine)
    await ask_questions(harness, practice, theirs)
    provider = await provider_account(harness, practice)

    own = await harness.client.get(_words_path(mine), headers=provider)
    foreign = await harness.client.get(_words_path(theirs), headers=provider)

    assert own.status_code == 200, own.text
    assert own.json()["pages"] == []
    assert foreign.status_code == 404
    rows = await access_log(harness, practice.admin)
    assert [entry for entry in rows if entry["action"] == "opened scanned page text"] == []
