import pytest
from sqlalchemy import update

from app.core.db import SessionFactory
from app.models import Note
from app.services.placement import refresh_placement
from app.services.separate_visits import NOT_SAME_VISIT
from tests.api.inbox_helpers import ask_provider
from tests.api.payer_helpers import add_payer
from tests.api.quality_helpers import read_as
from tests.api.review_helpers import approve, note_detail, provider_requests, provider_session, sign_answers
from tests.api.same_visit_helpers import SAME_VISIT, one_visit_twice, placement, separate, status_of
from tests.builders import marisol_report, read_next_note
from tests.fakes import NOTE_TEXT, text_pdf


async def replace_pdf(harness, practice, note_id: str) -> None:
    files = {"file": ("amended.pdf", text_pdf(f"{NOTE_TEXT} Amended after the visit."), "application/pdf")}
    replaced = await harness.client.post(f"/api/notes/{note_id}/document", headers=practice.admin, files=files)
    assert replaced.json() == {"status": "queued"}


async def provider_addendum(harness, practice, note_id: str) -> None:
    provider = await provider_session(harness, await ask_provider(harness, practice.admin, note_id))
    [request] = await provider_requests(harness, provider)
    signed = await sign_answers(harness, provider, request["id"], [{"key": "dx:N18.30", "choice": "Yes"}])
    assert signed.status_code == 200, signed.text


async def payer_retry(harness, practice, note_id: str) -> None:
    medicare = await add_payer(harness, practice, "Medicare Part B", "medicare")
    chosen = await harness.client.put(f"/api/notes/{note_id}/payer", headers=practice.admin, json={"payer": medicare})
    assert chosen.status_code == 200, chosen.text
    again = await harness.client.post(f"/api/notes/{note_id}/retry", headers=practice.admin)
    assert again.json() == {"status": "queued"}


@pytest.mark.parametrize("read_again", [replace_pdf, provider_addendum, payer_retry], ids=["pdf", "addendum", "retry"])
async def test_a_note_waiting_to_be_read_again_holds_nothing_until_it_is_read_and_is_never_placed_unread(
    harness, icd_catalog, read_again
):
    practice, first, second = await one_visit_twice(harness, icd_catalog, marisol_report())

    await read_again(harness, practice, second)

    for note_id, other in ((first, second), (second, first)):
        refused = await separate(harness, practice, note_id, other)
        assert (refused.status_code, refused.json()["message"]) == (409, NOT_SAME_VISIT)
    assert await status_of(second) == "queued"
    assert (await note_detail(harness, practice, first))["same_visits"] == []
    assert (await approve(harness, practice, second)).status_code == 409

    await read_next_note(harness, icd_catalog, read_as(marisol_report(), "Marisol Reyes"))

    assert await status_of(second) == "ready"
    assert [await placement(note_id) for note_id in (first, second)] == [SAME_VISIT, SAME_VISIT]


@pytest.mark.parametrize("waiting", ["queued", "reading", "failed"])
async def test_placing_a_note_that_waits_for_its_reading_leaves_it_waiting(harness, icd_catalog, waiting):
    _, _, second = await one_visit_twice(harness, icd_catalog)
    async with SessionFactory() as db:
        await db.execute(update(Note).where(Note.id == second).values(status=waiting))
        await db.commit()

    async with SessionFactory() as db:
        await refresh_placement(db, await db.get_one(Note, second))
        await db.commit()

    assert await status_of(second) == waiting
