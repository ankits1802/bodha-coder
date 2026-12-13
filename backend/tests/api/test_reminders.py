from datetime import datetime, timedelta

from sqlalchemy import select, update

from app.core.db import SessionFactory, exclusive_job
from app.models import AddendumRequest, ProviderMessage, utcnow
from app.schedule import REMINDER_LOCK, send_reminders_once
from app.services.reminders import expire_requests
from tests.api.review_helpers import send_next_morning_reminders
from tests.builders import maintenance, reviewed_note
from tests.timing import promptly

QUESTION = {"key": "dx:N18.30", "text": "What stage is the kidney disease?"}
EXTENSION = timedelta(hours=48)


async def _ask(harness, practice, note_id) -> str:
    response = await harness.client.post(
        f"/api/notes/{note_id}/ask", headers=practice.admin, json={"questions": [QUESTION], "channel": "email"}
    )
    assert response.status_code == 200, response.text
    return harness.messenger.last_fragment()


async def _set_on_requests(**values) -> None:
    async with SessionFactory() as db:
        await db.execute(update(AddendumRequest).values(**values))
        await db.commit()


async def _age_messages(hours: int) -> None:
    async with SessionFactory() as db:
        await maintenance(db)
        aged = ProviderMessage.created_at - timedelta(hours=hours)
        await db.execute(update(ProviderMessage).values(created_at=aged))
        await db.commit()


async def _deadline() -> datetime:
    async with SessionFactory() as db:
        return await db.scalar(select(AddendumRequest.expires_at))


async def test_a_reminder_adds_a_link_and_the_earlier_link_keeps_working(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    first_link = await _ask(harness, practice, note_id)

    assert await send_next_morning_reminders(harness) == 1
    to, body = harness.messenger.sent[-1]
    assert (to, harness.messenger.subjects[-1]) == (
        "varga@clinic.example.com",
        "Reminder: 1 visit note needs your answers - Lakeside",
    )
    fresh_link = harness.messenger.last_fragment()
    assert fresh_link != first_link
    assert (await harness.client.post("/api/respond/code", json={"token": first_link})).status_code == 200
    assert (await harness.client.post("/api/respond/code", json={"token": fresh_link})).status_code == 200

    async with SessionFactory() as db:
        notify_at = await db.scalar(select(AddendumRequest.notify_at))
    detail = (await harness.client.get(f"/api/notes/{note_id}", headers=practice.admin)).json()
    [request] = detail["requests"]
    assert (request["reminders"], request["scheduled_at"]) == (1, None)
    assert request["emailed_at"] is not None and notify_at is not None


async def test_a_manual_reminder_waits_a_day_and_extends_the_deadline_only_once(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    await _ask(harness, practice, note_id)
    deadline = await _deadline()
    remind = f"/api/notes/{note_id}/remind"

    too_soon = await harness.client.post(remind, headers=practice.admin, json={"extend": True})
    assert too_soon.status_code == 409
    assert too_soon.json()["message"].startswith("The provider was emailed on ")
    assert await _deadline() == deadline

    await _age_messages(25)
    extended = await harness.client.post(remind, headers=practice.admin, json={"extend": True})
    assert extended.status_code == 200, extended.text
    assert extended.json()["extended"] is True
    assert await _deadline() == deadline + EXTENSION
    assert harness.messenger.subjects[-1] == "Reminder: 1 visit note needs your answers - Lakeside"

    await _age_messages(25)
    again = await harness.client.post(remind, headers=practice.admin, json={"extend": True})
    assert (again.status_code, again.json()["message"]) == (409, "the deadline was already extended once")
    plain = await harness.client.post(remind, headers=practice.admin)
    assert (plain.status_code, plain.json()["extended"]) == (200, True)
    assert await _deadline() == deadline + EXTENSION


async def test_an_expired_request_hands_the_note_back_and_releases_the_claim(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    await _ask(harness, practice, note_id)
    assert (await harness.client.post(f"/api/notes/{note_id}/approve", headers=practice.admin)).status_code == 409
    await _set_on_requests(expires_at=utcnow() - timedelta(minutes=1))

    async with SessionFactory() as db:
        assert await expire_requests(db, harness.messenger) == 1
    detail = (await harness.client.get(f"/api/notes/{note_id}", headers=practice.admin)).json()
    assert detail["requests"][0]["status"] == "expired"
    assert (detail["note"]["lane"], detail["note"]["lane_reason"]) == ("coder", "code_changes")
    assert (await harness.client.post(f"/api/notes/{note_id}/approve", headers=practice.admin)).status_code == 200


async def test_the_reminder_pass_runs_in_one_worker_at_a_time(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    await _ask(harness, practice, note_id)
    await _set_on_requests(expires_at=utcnow() - timedelta(minutes=1))

    async with SessionFactory() as holder, exclusive_job(holder, REMINDER_LOCK) as held:
        assert held
        assert await promptly(send_reminders_once(harness.messenger)) is False
        assert await _statuses() == ["sent"]

    assert await send_reminders_once(harness.messenger) is True
    assert await _statuses() == ["expired"]


async def _statuses() -> list[str]:
    async with SessionFactory() as db:
        return list((await db.scalars(select(AddendumRequest.status))).all())


async def test_an_expired_request_is_asked_again_with_the_same_questions(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    await _ask(harness, practice, note_id)
    await _set_on_requests(expires_at=utcnow() - timedelta(minutes=1))
    async with SessionFactory() as db:
        await expire_requests(db, harness.messenger)
    [expired] = (await harness.client.get(f"/api/notes/{note_id}", headers=practice.admin)).json()["requests"]

    again = await harness.client.post(
        f"/api/notes/{note_id}/ask-again", headers=practice.admin, json={"request_id": expired["id"]}
    )
    twice = await harness.client.post(
        f"/api/notes/{note_id}/ask-again", headers=practice.admin, json={"request_id": expired["id"]}
    )

    assert again.status_code == 200, again.text
    assert twice.status_code == 409
    requests = (await harness.client.get(f"/api/notes/{note_id}", headers=practice.admin)).json()["requests"]
    assert [(item["status"], item["questions"]) for item in requests] == [
        ("expired", expired["questions"]),
        ("sent", expired["questions"]),
    ]
    assert harness.messenger.subjects[-1] == "1 visit note needs your answers - Lakeside"


async def test_remind_and_cancel_act_on_the_request_they_name_when_a_note_has_two_open(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    await _ask(harness, practice, note_id)
    written = {"written": ["Was the visit by video or in person?"], "channel": "email"}
    asked = await harness.client.post(f"/api/notes/{note_id}/ask", headers=practice.admin, json=written)
    assert asked.status_code == 200, asked.text
    first, second = (await harness.client.get(f"/api/notes/{note_id}", headers=practice.admin)).json()["requests"]
    await _age_messages(25)

    reminded = await harness.client.post(
        f"/api/notes/{note_id}/remind", headers=practice.admin, json={"request_id": second["id"]}
    )
    cancelled = await harness.client.post(
        f"/api/notes/{note_id}/cancel-request", headers=practice.admin, json={"request_id": second["id"]}
    )

    assert (reminded.status_code, cancelled.status_code) == (200, 200)
    requests = (await harness.client.get(f"/api/notes/{note_id}", headers=practice.admin)).json()["requests"]
    assert [(item["id"], item["status"], item["reminders"]) for item in requests] == [
        (first["id"], "sent", 0),
        (second["id"], "cancelled", 1),
    ]
