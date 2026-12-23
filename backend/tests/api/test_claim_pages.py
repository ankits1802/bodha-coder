from __future__ import annotations

import pytest
from sqlalchemy import select

from app.core.db import SessionFactory
from app.models import ClaimExportItem
from app.services import claim_pages
from app.services.claim_pages import read_until_full
from tests.api.claim_helpers import SFTP, approved_note, billing_row, ok, second_approved_note, set_up_billing

SEND = "/api/billing/claim-submissions"


async def _pages_of(monkeypatch, rows: list[int], *, page: int) -> tuple[list[int], list[int]]:
    monkeypatch.setattr(claim_pages, "PAGE", page)
    offsets = []

    async def read(offset: int, limit: int) -> list[int]:
        offsets.append(offset)
        return rows[offset : offset + limit]

    async def keep(found: list[int]) -> list[int]:
        return [row for row in found if row % 2 == 0]

    return await read_until_full(read, keep, key=lambda row: row), offsets


@pytest.mark.parametrize(
    ("rows", "kept", "offsets"),
    [
        ([1, 3, 5, 7, 2, 4, 6], [2, 4], [0, 2, 4]),
        ([1, 3, 2], [2], [0, 2]),
        ([1, 2, 2, 4], [2, 4], [0, 2]),
        ([], [], [0]),
    ],
)
async def test_pages_are_read_until_enough_rows_are_kept_and_no_row_is_kept_twice(monkeypatch, rows, kept, offsets):
    assert await _pages_of(monkeypatch, rows, page=2) == (kept, offsets)


@pytest.mark.usefixtures("clearinghouse_key")
async def test_a_ready_claim_behind_a_page_of_unready_ones_is_sent(harness, icd_catalog, monkeypatch):
    practice, unready = await approved_note(harness, icd_catalog)
    ready = await second_approved_note(harness, icd_catalog, practice)
    await set_up_billing(harness, practice, ready, connection=SFTP)
    monkeypatch.setattr(claim_pages, "PAGE", 1)

    ok(await harness.client.post(SEND, headers=practice.admin, json={}))

    assert (await billing_row(harness, practice, ready, show="exported"))["claim"]["status"] == "sent"
    assert (await billing_row(harness, practice, unready))["claim"]["status"] == "missing"


@pytest.mark.usefixtures("clearinghouse_key")
@pytest.mark.parametrize(("path", "first_read"), [("/api/billing/claim-lines", 0), ("/api/billing/export", 1)])
async def test_an_export_reads_on_past_a_page_of_visits_that_are_being_sent(
    harness, icd_catalog, monkeypatch, path, first_read
):
    practice, earlier = await approved_note(harness, icd_catalog)
    notes = [earlier, await second_approved_note(harness, icd_catalog, practice)]
    sending, open_note = notes[first_read], notes[1 - first_read]
    await set_up_billing(harness, practice, sending, connection=SFTP)
    monkeypatch.setattr(claim_pages, "PAGE", 1)
    upload, answers = harness.link.upload, []

    async def upload_while_a_biller_exports(target, folder: str, name: str, data: bytes) -> None:
        answers.append((await harness.client.post(path, headers=practice.admin, json={})).status_code)
        await upload(target, folder, name, data)

    monkeypatch.setattr(harness.link, "upload", upload_while_a_biller_exports)
    ok(await harness.client.post(SEND, headers=practice.admin, json={"note_ids": [sending]}))

    async with SessionFactory() as db:
        exported = list(await db.scalars(select(ClaimExportItem.note_id)))
    assert (answers, exported) == ([200], [open_note])
