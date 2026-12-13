from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.core.calendar import zone_named
from app.core.db import SessionFactory
from app.core.errors import Conflict
from app.models import AddendumRequest, Note, Practice, Provider, ProviderMessage, ProviderMessageRequest, utcnow
from app.services.attention import mark_escalated
from app.services.audit_guard import AUDIT_NOTE_REFUSAL
from app.services.level_changes import level_request
from app.services.level_followups import ask_for_addendum
from app.services.provider_home import level_correct_in_month
from app.services.provider_links import link_requests, open_requests, waiting_requests
from app.services.provider_mail import next_daily_send
from app.services.provider_messages import send_due_messages, send_now
from tests.api.audit_helpers import project_id, read_audit_note
from tests.api.quality_helpers import matching_report
from tests.api.request_rows import add_request, date_requests
from tests.builders import invite_member, practice_with_provider, sign_in

QUESTION = {"key": "dx:N18.30", "text": "What stage is the kidney disease?"}
COMPLIANCE_EMAIL = "compliance@lakeside.example.com"


async def _audit_note(harness, icd_catalog, report=None):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    return practice, await read_audit_note(harness, practice, icd_catalog, project, 1, report=report)


async def _requests_for(note_id: str) -> int:
    async with SessionFactory() as db:
        return await db.scalar(select(func.count(AddendumRequest.id)).where(AddendumRequest.note_id == note_id)) or 0


async def _project_of(note_id: str, project: str | None) -> str | None:
    async with SessionFactory() as db:
        note = await db.get_one(Note, note_id)
        before, note.project_id = note.project_id, project
        await db.commit()
        return before


async def _seeded(note_id: str, *, hours_ago: int = 1, status: str = "sent") -> str:
    project = await _project_of(note_id, None)
    sent_at = utcnow() - timedelta(hours=hours_ago)
    seeded = await add_request(note_id, keys=("dx:N18.30",), sent_at=sent_at, status=status)
    await _project_of(note_id, project)
    return seeded


async def _asked_by_message(practice, request_id: str, note_id: str, *, hours_ago: int) -> None:
    async with SessionFactory() as db:
        message = ProviderMessage(practice_id=practice.id, provider_id=practice.provider_id, kind="asked")
        message.channel, message.token_hash = "email", "1" * 64
        db.add(message)
        await db.flush()
        db.add(
            ProviderMessageRequest(practice_id=practice.id, message_id=message.id, request_id=request_id, role="asked")
        )
        await db.commit()
    await date_requests(note_id, asked_at=utcnow() - timedelta(hours=hours_ago))


async def test_asking_for_an_addendum_on_an_audit_note_is_refused_and_nothing_is_sent(harness, icd_catalog):
    practice, note_id = await _audit_note(harness, icd_catalog)
    before = len(harness.messenger.sent)

    asked = await harness.client.post(
        f"/api/notes/{note_id}/ask", headers=practice.admin, json={"questions": [QUESTION], "channel": "email"}
    )

    assert (asked.status_code, asked.json()["message"]) == (409, AUDIT_NOTE_REFUSAL)
    assert await _requests_for(note_id) == 0
    assert len(harness.messenger.sent) == before


async def test_compliance_asking_on_an_audit_note_is_refused(harness, icd_catalog):
    practice, note_id = await _audit_note(harness, icd_catalog)
    await invite_member(harness, practice, name="Jordan Diaz", email=COMPLIANCE_EMAIL, role="compliance")
    compliance = await sign_in(harness.client, COMPLIANCE_EMAIL, secret_box=practice.secrets)

    asked = await harness.client.post(
        f"/api/notes/{note_id}/ask", headers=compliance, json={"questions": [QUESTION], "channel": "email"}
    )

    assert (asked.status_code, asked.json()["message"]) == (409, AUDIT_NOTE_REFUSAL)
    assert await _requests_for(note_id) == 0


async def test_asking_again_after_an_expired_request_is_refused_on_an_audit_note(harness, icd_catalog):
    practice, note_id = await _audit_note(harness, icd_catalog)
    expired = await _seeded(note_id, hours_ago=100, status="expired")

    again = await harness.client.post(
        f"/api/notes/{note_id}/ask-again", headers=practice.admin, json={"request_id": expired}
    )

    assert (again.status_code, again.json()["message"]) == (409, AUDIT_NOTE_REFUSAL)
    assert await _requests_for(note_id) == 1


async def test_a_level_change_request_and_a_bodha_follow_up_refuse_an_audit_note(harness, icd_catalog):
    _, note_id = await _audit_note(harness, icd_catalog)
    earlier = await _seeded(note_id)
    async with SessionFactory() as db:
        note = await db.get_one(Note, note_id)
        with pytest.raises(Conflict):
            await level_request(db, None, note, snapshot=None, findings=[])
        with pytest.raises(Conflict):
            await ask_for_addendum(db, note, await db.get_one(AddendumRequest, earlier))
    assert await _requests_for(note_id) == 1


async def test_a_request_on_an_audit_note_is_never_mailed_now_or_in_the_morning(harness, icd_catalog):
    _, note_id = await _audit_note(harness, icd_catalog)
    await _seeded(note_id)
    before = len(harness.messenger.sent)
    async with SessionFactory() as db:
        note = await db.get_one(Note, note_id)
        provider = await db.get_one(Provider, note.provider_id)
        await send_now(db, harness.messenger, provider, utcnow())
        await db.commit()
    async with SessionFactory() as db:
        zone = zone_named((await db.get_one(Practice, provider.practice_id)).time_zone)
        morning = next_daily_send(utcnow(), zone) + timedelta(minutes=30)
        sent = await send_due_messages(db, harness.messenger, morning)

    assert sent == 0
    assert len(harness.messenger.sent) == before
    async with SessionFactory() as db:
        assert await db.scalar(select(func.count(ProviderMessage.id))) == 0


async def test_reminding_on_an_audit_note_finds_no_request_and_reminds_no_one(harness, icd_catalog):
    practice, note_id = await _audit_note(harness, icd_catalog)
    await _seeded(note_id, hours_ago=50)
    before = len(harness.messenger.sent)

    one = await harness.client.post(f"/api/notes/{note_id}/remind", headers=practice.admin)
    many = await harness.client.post("/api/notes/remind", headers=practice.admin, json={"note_ids": [note_id]})

    assert one.status_code == 404
    assert many.json() == {"reminded": [], "skipped": [note_id]}
    assert len(harness.messenger.sent) == before


async def test_an_unanswered_request_on_an_audit_note_is_never_escalated(harness, icd_catalog):
    practice, note_id = await _audit_note(harness, icd_catalog)
    request_id = await _seeded(note_id, hours_ago=60)
    await _asked_by_message(practice, request_id, note_id, hours_ago=60)
    async with SessionFactory() as db:
        assert await mark_escalated(db, practice.id, now=utcnow()) == 0
        await db.commit()
    async with SessionFactory() as db:
        assert await db.scalar(select(AddendumRequest.escalated_at)) is None

    await _project_of(note_id, None)
    async with SessionFactory() as db:
        assert await mark_escalated(db, practice.id, now=utcnow()) == 1


async def test_my_notes_and_the_secure_link_never_show_an_audit_note(harness, icd_catalog):
    practice, note_id = await _audit_note(harness, icd_catalog, matching_report())
    request_id = await _seeded(note_id)
    answered = await _seeded(note_id, status="answered")
    async with SessionFactory() as db:
        note = await db.get_one(Note, note_id)
        zone = zone_named((await db.get_one(Practice, practice.id)).time_zone)
        note.status, note.service_date = "queued", utcnow().astimezone(zone).date()
        message = ProviderMessage(practice_id=practice.id, provider_id=practice.provider_id, kind="asked")
        message.channel, message.token_hash = "email", "0" * 64
        db.add(message)
        await db.flush()
        for linked in (request_id, answered):
            db.add(
                ProviderMessageRequest(practice_id=practice.id, message_id=message.id, request_id=linked, role="asked")
            )
        await db.commit()
    async with SessionFactory() as db:
        assert await open_requests(db, practice.provider_id, practice.id, utcnow()) == []
        assert await waiting_requests(db, practice.provider_id, practice.id) == []
        assert await link_requests(db, message.id) == []
        provider, row = await db.get_one(Provider, practice.provider_id), await db.get_one(Practice, practice.id)
        assert (await db.get_one(Note, note_id)).level_group == "level_correct"
        assert await level_correct_in_month(db, provider, row, utcnow()) == 0
