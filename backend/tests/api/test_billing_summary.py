from datetime import timedelta

from sqlalchemy import select, update

from app.core.db import SessionFactory
from app.models import AddendumRequest, Note, utcnow
from app.services.billing import safe_cell
from app.services.reminders import expire_requests
from tests.api.review_helpers import asked_about_lower_level
from tests.builders import reviewed_note

HELD_QUESTION = {"questions": [{"key": "dx:N18.30", "text": "What stage?"}], "channel": "email", "hold": True}
NOT_OPEN = "this note is not open for review"


async def _summary(harness, practice) -> dict[str, int]:
    listed = (await harness.client.get("/api/billing", headers=practice.admin)).json()
    return _checked(listed)


def _checked(listed: dict) -> dict[str, int]:
    summary = dict(listed["summary"])
    assert summary.pop("changed_in_review") == sum(row["changed"] > 0 for row in listed["items"])
    return summary


async def _expire_requests(harness) -> None:
    async with SessionFactory() as db:
        await db.execute(update(AddendumRequest).values(expires_at=utcnow() - timedelta(minutes=1)))
        await db.commit()
        await expire_requests(db, harness.messenger)


async def _request_count() -> int:
    async with SessionFactory() as db:
        return len((await db.scalars(select(AddendumRequest.id))).all())


async def test_billing_counts_ready_and_exported_today(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    await harness.client.post(f"/api/notes/{note_id}/ask", headers=practice.admin, json=HELD_QUESTION)
    assert await _summary(harness, practice) == {"ready": 0, "exported_today": 0, "held_for_provider": 0}

    await _expire_requests(harness)
    await harness.client.post(f"/api/notes/{note_id}/approve", headers=practice.admin)
    assert await _summary(harness, practice) == {"ready": 1, "exported_today": 0, "held_for_provider": 0}

    await harness.client.post("/api/billing/export", headers=practice.admin, json={})
    assert await _summary(harness, practice) == {"ready": 0, "exported_today": 1, "held_for_provider": 0}


async def test_held_for_provider_counts_the_approved_visits_the_list_marks_as_held(harness, icd_catalog):
    practice, _, _ = await asked_about_lower_level(harness, icd_catalog)

    listed = (await harness.client.get("/api/billing", headers=practice.admin)).json()

    assert [row["held"] for row in listed["items"]] == [True]
    assert _checked(listed) == {"ready": 1, "exported_today": 0, "held_for_provider": 1}
    assert listed["summary"]["changed_in_review"] == 1


async def test_an_approved_note_takes_no_held_question(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    await harness.client.post(f"/api/notes/{note_id}/approve", headers=practice.admin)

    asked = await harness.client.post(f"/api/notes/{note_id}/ask", headers=practice.admin, json=HELD_QUESTION)

    assert (asked.status_code, asked.json()["message"]) == (409, NOT_OPEN)
    assert await _request_count() == 0
    assert await _summary(harness, practice) == {"ready": 1, "exported_today": 0, "held_for_provider": 0}


async def test_an_expired_held_question_is_not_asked_again_once_the_note_is_approved(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    await harness.client.post(f"/api/notes/{note_id}/ask", headers=practice.admin, json=HELD_QUESTION)
    await _expire_requests(harness)
    await harness.client.post(f"/api/notes/{note_id}/approve", headers=practice.admin)
    async with SessionFactory() as db:
        expired = await db.scalar(select(AddendumRequest.id))

    again = await harness.client.post(
        f"/api/notes/{note_id}/ask-again", headers=practice.admin, json={"request_id": expired}
    )

    assert (again.status_code, again.json()["message"]) == (409, NOT_OPEN)
    assert await _request_count() == 1
    assert await _summary(harness, practice) == {"ready": 1, "exported_today": 0, "held_for_provider": 0}


async def test_exported_today_counts_exactly_the_visits_the_today_view_lists(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    await harness.client.post(f"/api/notes/{note_id}/approve", headers=practice.admin)
    await harness.client.post("/api/billing/export", headers=practice.admin, json={})

    today = (await harness.client.get("/api/billing?show=today", headers=practice.admin)).json()
    assert ([row["id"] for row in today["items"]], today["total"], today["summary"]["exported_today"]) == (
        [note_id],
        1,
        1,
    )

    async with SessionFactory() as db:
        await db.execute(update(Note).where(Note.id == note_id).values(exported_at=utcnow() - timedelta(days=2)))
        await db.commit()
    later = (await harness.client.get("/api/billing?show=today", headers=practice.admin)).json()
    exported = (await harness.client.get("/api/billing?show=exported", headers=practice.admin)).json()
    assert (later["items"], later["total"], later["summary"]["exported_today"]) == ([], 0, 0)
    assert [row["id"] for row in exported["items"]] == [note_id]


async def test_an_export_can_be_downloaded_again_without_changing_it(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    await harness.client.post(f"/api/notes/{note_id}/approve", headers=practice.admin)
    first = await harness.client.post("/api/billing/export", headers=practice.admin, json={})
    exported = (await harness.client.get("/api/billing?show=exported", headers=practice.admin)).json()["items"][0]

    again = await harness.client.post(
        "/api/billing/export", headers=practice.admin, json={"note_ids": [note_id], "again": True}
    )
    assert again.text == first.text
    later = (await harness.client.get("/api/billing?show=exported", headers=practice.admin)).json()["items"][0]
    assert later["exported_at"] == exported["exported_at"]
    refused = await harness.client.post("/api/billing/export", headers=practice.admin, json={"again": True})
    assert refused.status_code == 422


def test_spreadsheet_formulas_are_neutralised():
    assert safe_cell("=HYPERLINK(1)") == "'=HYPERLINK(1)"
    assert safe_cell("@SUM(A1)") == "'@SUM(A1)"
    assert safe_cell("99214-25") == "99214-25"
    assert safe_cell(None) == ""
