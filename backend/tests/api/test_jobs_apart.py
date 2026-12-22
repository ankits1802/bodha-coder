from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import select, update

from app.core.db import SessionFactory
from app.models import AddendumRequest, utcnow
from app.schedule import send_reminders_once
from app.services import reminders
from app.services.digests import send_due_digests
from app.services.reminders import expire_requests
from tests.api.scripted_mail import ScriptedMail
from tests.api.test_digest_delivery import HALF_PAST_SEVEN_IN_CHICAGO
from tests.builders import practice_with_provider, read_next_note, upload_note

HARBOR = "admin@harbor.example.com"
QUESTION = {"key": "dx:N18.30", "text": "What stage is the kidney disease?"}


async def test_a_daily_summary_failing_for_one_practice_never_stops_the_next(harness):
    await practice_with_provider(harness)
    await practice_with_provider(harness, name="Harbor", admin_email=HARBOR)
    mail = ScriptedMail(broken={"admin@lakeside.example.com"})

    async with SessionFactory() as db:
        with pytest.raises(RuntimeError):
            await send_due_digests(db, mail, HALF_PAST_SEVEN_IN_CHICAGO)

    assert mail.sent == [HARBOR]


async def _two_lapsed_requests(harness, icd_catalog) -> list[str]:
    for name, admin in (("Lakeside", "admin@lakeside.example.com"), ("Harbor", HARBOR)):
        practice = await practice_with_provider(harness, name=name, admin_email=admin)
        assert (await upload_note(harness, practice)).status_code == 200
        await read_next_note(harness, icd_catalog)
        note_id = (await harness.client.get("/api/notes", headers=practice.admin)).json()["items"][0]["id"]
        asked = await harness.client.post(
            f"/api/notes/{note_id}/ask", headers=practice.admin, json={"questions": [QUESTION], "channel": "email"}
        )
        assert asked.status_code == 200, asked.text
    async with SessionFactory() as db:
        await db.execute(update(AddendumRequest).values(expires_at=utcnow() - timedelta(minutes=1)))
        await db.commit()
        return list(await db.scalars(select(AddendumRequest.note_id).order_by(AddendumRequest.created_at)))


async def test_a_request_that_cannot_expire_never_holds_up_the_others_or_the_summaries(
    harness, icd_catalog, monkeypatch
):
    stuck, free = await _two_lapsed_requests(harness, icd_catalog)
    place, summaries = reminders.refresh_placement, []

    async def refresh(db, note) -> None:
        if note.id == stuck:
            raise RuntimeError("this note cannot be placed")
        await place(db, note)

    async def summarise(*_: object) -> int:
        summaries.append("sent")
        return 0

    monkeypatch.setattr(reminders, "refresh_placement", refresh)
    monkeypatch.setattr("app.schedule.send_due_digests", summarise)

    with pytest.raises(RuntimeError):
        await send_reminders_once(harness.messenger)

    async with SessionFactory() as db:
        rows = await db.execute(select(AddendumRequest.note_id, AddendumRequest.status))
        assert dict(rows.tuples().all()) == {stuck: "sent", free: "expired"}
    assert summaries == ["sent"]

    monkeypatch.setattr(reminders, "refresh_placement", place)
    async with SessionFactory() as db:
        assert await expire_requests(db, harness.messenger) == 1
