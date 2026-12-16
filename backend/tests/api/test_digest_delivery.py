from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from app.core.db import SessionFactory
from app.models import Activity, User
from app.services.digests import DIGEST_MAILED, DIGEST_SENT, send_due_digests
from app.services.mail_ledger import RECIPIENT_FIELD
from tests.api.scripted_mail import ScriptedMail
from tests.builders import invite_member, reviewed_note
from tests.timing import promptly

HALF_PAST_SEVEN_IN_CHICAGO = datetime(2026, 11, 27, 13, 30, tzinfo=UTC)
DAY = "2026-11-27"
ADMIN = "admin@lakeside.example.com"
CODER = "priya@lakeside.example.com"


async def digests(mail: ScriptedMail) -> int:
    async with SessionFactory() as db:
        return await send_due_digests(db, mail, HALF_PAST_SEVEN_IN_CHICAGO)


async def ledger(practice_id: str) -> tuple[list[str], list[str]]:
    async with SessionFactory() as db:
        mailed = await db.scalars(
            select(Activity.changes).where(Activity.practice_id == practice_id, Activity.action == DIGEST_MAILED)
        )
        ids = [item["after"] for changes in mailed.all() for item in changes if item["field"] == RECIPIENT_FIELD]
        emails = await db.scalars(select(User.email).where(User.id.in_(ids)))
        days = await db.scalars(
            select(Activity.detail).where(Activity.practice_id == practice_id, Activity.action == DIGEST_SENT)
        )
        return sorted(emails.all()), list(days.all())


async def admin_and_coder(harness, icd_catalog) -> str:
    practice, _ = await reviewed_note(harness, icd_catalog)
    await invite_member(harness, practice, name="Priya Nair", email=CODER, role="coder")
    return practice.id


async def test_a_stop_while_a_digest_is_in_flight_records_it_and_the_next_run_mails_only_the_rest(harness, icd_catalog):
    practice_id = await admin_and_coder(harness, icd_catalog)
    mail = ScriptedMail(held=ADMIN)
    job = asyncio.ensure_future(digests(mail))
    await promptly(mail.holding.wait())

    job.cancel()
    mail.let_go.set()
    await promptly(asyncio.wait([job]))

    assert job.cancelled()
    assert await ledger(practice_id) == ([ADMIN], [])
    assert await digests(mail) == 1
    assert await digests(mail) == 0
    assert mail.sent == [ADMIN, CODER]
    assert await ledger(practice_id) == ([ADMIN, CODER], [DAY])


async def test_an_error_partway_keeps_the_digests_already_mailed_and_the_next_run_mails_the_rest(harness, icd_catalog):
    practice_id = await admin_and_coder(harness, icd_catalog)
    mail = ScriptedMail(broken={CODER})

    with pytest.raises(RuntimeError):
        await digests(mail)
    mail.broken.clear()

    assert await digests(mail) == 1
    assert mail.sent == [ADMIN, CODER]
    assert await ledger(practice_id) == ([ADMIN, CODER], [DAY])


async def test_a_digest_the_mail_service_refused_is_not_tried_again_that_day(harness, icd_catalog):
    practice_id = await admin_and_coder(harness, icd_catalog)
    mail = ScriptedMail(refused={CODER})

    assert await digests(mail) == 1
    mail.refused.clear()

    assert await digests(mail) == 0
    assert mail.sent == [ADMIN]
    assert await ledger(practice_id) == ([ADMIN], [DAY])
