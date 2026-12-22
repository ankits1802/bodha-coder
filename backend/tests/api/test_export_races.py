import pytest
from sqlalchemy import select

from app.core.db import SessionFactory
from app.models import ClaimExportItem, Note
from tests.api.claim_helpers import approved_note, billing_row, ok, ready_claim

SEND = "/api/billing/claim-submissions"
EXPORT = "/api/billing/export"
CLAIM_LINES = "/api/billing/claim-lines"
VOID = "/api/notes/void"


async def _exported_items(practice) -> list[str]:
    async with SessionFactory() as db:
        query = select(ClaimExportItem.note_id).where(ClaimExportItem.practice_id == practice.id)
        return list(await db.scalars(query))


@pytest.mark.parametrize("path", [EXPORT, CLAIM_LINES])
async def test_a_second_export_while_the_first_is_writing_its_file_finds_nothing_left(
    harness, icd_catalog, monkeypatch, path
):
    practice, note_id = await approved_note(harness, icd_catalog)
    put, second = harness.store.put, []

    async def put_while_another_biller_exports(key: str, data: bytes, *, content_type: str) -> None:
        if not second:
            second.append(None)
            second[0] = (await harness.client.post(path, headers=practice.admin, json={})).status_code
        await put(key, data, content_type=content_type)

    monkeypatch.setattr(harness.store, "put", put_while_another_biller_exports)

    assert (await harness.client.post(path, headers=practice.admin, json={})).status_code == 200

    assert second == [422]
    assert await _exported_items(practice) == [note_id]


@pytest.mark.usefixtures("clearinghouse_key")
async def test_a_visit_cannot_be_reopened_while_its_claim_file_is_being_sent(harness, icd_catalog, monkeypatch):
    practice, note_id = await ready_claim(harness, icd_catalog)
    upload, reopened = harness.link.upload, []

    async def upload_while_a_coder_reopens(target, folder: str, name: str, data: bytes) -> None:
        response = await harness.client.post(f"/api/notes/{note_id}/reopen", headers=practice.admin)
        reopened.append(response.status_code)
        await upload(target, folder, name, data)

    monkeypatch.setattr(harness.link, "upload", upload_while_a_coder_reopens)

    ok(await harness.client.post(SEND, headers=practice.admin, json={}))

    assert reopened == [409]
    assert (await billing_row(harness, practice, note_id, show="exported"))["claim"]["status"] == "sent"


@pytest.mark.usefixtures("clearinghouse_key")
async def test_a_visit_is_not_voided_while_the_clearinghouse_holds_its_claim(harness, icd_catalog, monkeypatch):
    practice, note_id = await ready_claim(harness, icd_catalog)
    upload, answers = harness.link.upload, []
    body = {"note_ids": [note_id], "reason": "uploaded twice"}

    async def upload_while_an_admin_voids(target, folder: str, name: str, data: bytes) -> None:
        answers.append((await harness.client.post(VOID, headers=practice.admin, json=body)).status_code)
        await upload(target, folder, name, data)

    monkeypatch.setattr(harness.link, "upload", upload_while_an_admin_voids)

    ok(await harness.client.post(SEND, headers=practice.admin, json={}))
    answers.append((await harness.client.post(VOID, headers=practice.admin, json=body)).status_code)

    async with SessionFactory() as db:
        note = await db.get_one(Note, note_id)
    assert answers == [409, 409]
    assert (note.status, note.exported_at is not None) == ("exported", True)


@pytest.mark.usefixtures("clearinghouse_key")
async def test_no_export_takes_a_visit_whose_claim_file_is_being_sent(harness, icd_catalog, monkeypatch):
    practice, note_id = await ready_claim(harness, icd_catalog)
    upload, answers = harness.link.upload, []

    async def upload_while_a_biller_exports(target, folder: str, name: str, data: bytes) -> None:
        for path, body in ((EXPORT, {}), (CLAIM_LINES, {}), (CLAIM_LINES, {"note_ids": [note_id]})):
            answers.append((await harness.client.post(path, headers=practice.admin, json=body)).status_code)
        await upload(target, folder, name, data)

    monkeypatch.setattr(harness.link, "upload", upload_while_a_biller_exports)

    ok(await harness.client.post(SEND, headers=practice.admin, json={}))

    assert answers == [422, 422, 409]
    assert await _exported_items(practice) == []
