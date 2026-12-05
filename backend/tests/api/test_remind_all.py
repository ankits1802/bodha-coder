from datetime import timedelta

from sqlalchemy import update

from app.core.db import SessionFactory
from app.models import ProviderMessage
from tests.api.inbox_helpers import ask_provider
from tests.api.review_helpers import access_rows, read_note_for
from tests.builders import invite_member, maintenance, practice_with_provider, sign_in

WAITING = {"lane": "provider", "reason": "waiting_on_provider"}


async def _age_messages(hours: int) -> None:
    async with SessionFactory() as db:
        await maintenance(db)
        await db.execute(update(ProviderMessage).values(created_at=ProviderMessage.created_at - timedelta(hours=hours)))
        await db.commit()


async def _two_old_and_one_new(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    first = await read_note_for(harness, icd_catalog, practice, "first.pdf")
    second = await read_note_for(harness, icd_catalog, practice, "second.pdf")
    for note_id in (first, second):
        await ask_provider(harness, practice.admin, note_id)
    await _age_messages(49)
    fresh = await read_note_for(harness, icd_catalog, practice, "fresh.pdf")
    await ask_provider(harness, practice.admin, fresh)
    return practice, first, second, fresh


async def _queue_ids(harness, practice, **params) -> set[str]:
    response = await harness.client.get("/api/notes", headers=practice.admin, params=params)
    assert response.status_code == 200, response.text
    return {row["id"] for row in response.json()["items"]}


async def test_more_than_two_days_shows_only_requests_sent_over_48_hours_ago_and_still_open(harness, icd_catalog):
    practice, first, second, fresh = await _two_old_and_one_new(harness, icd_catalog)

    assert await _queue_ids(harness, practice, **WAITING) == {first, second, fresh}
    assert await _queue_ids(harness, practice, **WAITING, long_wait="true") == {first, second}

    cancelled = await harness.client.post(f"/api/notes/{first}/cancel-request", headers=practice.admin, json={})
    assert cancelled.status_code == 200, cancelled.text
    assert await _queue_ids(harness, practice, long_wait="true") == {second}


async def test_remind_all_sends_one_reminder_per_provider_and_skips_those_emailed_within_a_day(harness, icd_catalog):
    practice, first, second, fresh = await _two_old_and_one_new(harness, icd_catalog)
    sent_before = len(harness.messenger.sent)

    reminded = await harness.client.post(
        "/api/notes/remind", headers=practice.admin, json={"note_ids": [fresh, second, first]}
    )

    assert reminded.status_code == 200, reminded.text
    assert reminded.json() == {"reminded": [second, first], "skipped": [fresh]}
    assert len(harness.messenger.sent) == sent_before + 1
    assert harness.messenger.subjects[-1] == "Reminder: 2 visit notes need your answers - Lakeside"
    logged = [row["note_id"] for row in await access_rows(harness, practice) if row["action"] == "reminded provider"]
    assert sorted(logged) == sorted([first, second])

    again = await harness.client.post("/api/notes/remind", headers=practice.admin, json={"note_ids": [first, second]})

    assert again.json() == {"reminded": [], "skipped": [first, second]}
    assert len(harness.messenger.sent) == sent_before + 1


async def test_a_note_without_an_open_request_is_skipped_and_a_note_of_another_practice_is_not_found(
    harness, icd_catalog
):
    practice, first, _, _ = await _two_old_and_one_new(harness, icd_catalog)
    quiet = await read_note_for(harness, icd_catalog, practice, "quiet.pdf")
    other = await practice_with_provider(harness, name="Riverbend", admin_email="admin@riverbend.example.com")

    skipped = await harness.client.post("/api/notes/remind", headers=practice.admin, json={"note_ids": [quiet, first]})
    foreign = await harness.client.post("/api/notes/remind", headers=other.admin, json={"note_ids": [first]})

    assert skipped.json() == {"reminded": [first], "skipped": [quiet]}
    assert foreign.status_code == 404


async def test_a_biller_cannot_remind(harness, icd_catalog):
    practice, first, _, _ = await _two_old_and_one_new(harness, icd_catalog)
    await invite_member(harness, practice, name="Bea Biller", email="bea@lakeside.example.com", role="biller")
    biller = await sign_in(harness.client, "bea@lakeside.example.com")

    refused = await harness.client.post("/api/notes/remind", headers=biller, json={"note_ids": [first]})

    assert refused.status_code == 403
