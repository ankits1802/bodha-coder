from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from sqlalchemy import select

from app import schedule
from app.adapters.mail_headers import MailSender
from app.adapters.message_errors import MessageNotSent
from app.core.db import SessionFactory, exclusive_job
from app.core.security import hash_password
from app.models import Activity, User
from app.services.audit_log import record_activity
from app.services.release_notes import LOCK_PREFIX, MAILED, RECIPIENT_FIELD, SENT, release_notes
from tests.builders import PASSWORD, create_hq_user
from tests.timing import promptly

RELEASE = "2099-01-02"
NOTES = "What is new on 2 January\nLine one.\nLine two.\n"
ANA, BEN, CAL = "ana@bodha.example.com", "ben@bodha.example.com", "cal@bodha.example.com"
TEAM = [ANA, BEN, CAL]
BLOCKED = "bo@bodha.example.com"
LATE = "dee@bodha.example.com"
EVERYONE_HAS_IT = f"{RELEASE}: 3 of 3"


@dataclass
class ScriptedMail:
    sent: list[str] = field(default_factory=list)
    refused: set[str] = field(default_factory=set)
    broken: set[str] = field(default_factory=set)
    held: str | None = None
    holding: asyncio.Event = field(default_factory=asyncio.Event)
    let_go: asyncio.Event = field(default_factory=asyncio.Event)

    async def email(self, to: str, *, subject: str, body: str, sender: MailSender | None = None) -> None:
        if to in self.refused:
            raise MessageNotSent("the email was not sent (Throttling)")
        if to in self.broken:
            raise RuntimeError("the mail adapter broke")
        if to == self.held:
            self.holding.set()
            await self.let_go.wait()
        self.sent.append(to)

    async def sms(self, to: str, *, body: str) -> None:
        raise AssertionError("release notes never go by text")


@pytest.fixture
def shipped(monkeypatch, tmp_path: Path) -> Path:
    (tmp_path / f"{RELEASE}.txt").write_text(NOTES, encoding="utf-8")
    monkeypatch.setattr(schedule, "release_notes", lambda: release_notes(tmp_path))
    return tmp_path


async def hq_team() -> list[str]:
    for email in TEAM:
        await create_hq_user(email)
    async with SessionFactory() as db:
        blocked = User(email=BLOCKED, name="Bodha Admin", role="hq", status="blocked")
        blocked.password_hash = hash_password(PASSWORD)
        db.add(blocked)
        await db.commit()
        rows = await db.scalars(select(User.id).where(User.email.in_(TEAM)))
        return sorted(rows.all())


async def ledger() -> tuple[list[str], list[str]]:
    async with SessionFactory() as db:
        mailed = (await db.scalars(select(Activity.changes).where(Activity.action == MAILED))).all()
        sent = (await db.scalars(select(Activity.detail).where(Activity.action == SENT))).all()
    recipients = [item["after"] for changes in mailed for item in changes if item["field"] == RECIPIENT_FIELD]
    return sorted(recipients), list(sent)


def release_job(mail: ScriptedMail) -> asyncio.Future[None]:
    slots = asyncio.Semaphore(schedule.JOB_SLOTS)
    job = schedule.every(
        slots,
        schedule.RELEASE_NOTES_INTERVAL_SECONDS,
        "release notes",
        lambda: schedule.send_release_notes_once(mail),
    )
    return asyncio.ensure_future(job)


async def test_a_send_that_fails_is_tried_again_for_that_person_alone_until_everyone_has_the_release(shipped):
    team = await hq_team()
    mail = ScriptedMail(refused={BEN})

    await schedule.send_release_notes_once(mail)
    assert mail.sent == [ANA, CAL]
    assert (await ledger())[1] == []

    mail.refused.clear()
    await schedule.send_release_notes_once(mail)
    await schedule.send_release_notes_once(mail)

    assert mail.sent == [ANA, CAL, BEN]
    assert await ledger() == (team, [EVERYONE_HAS_IT])


async def test_an_error_from_the_mail_adapter_keeps_the_mails_already_sent_and_the_next_run_sends_the_rest(shipped):
    team = await hq_team()
    mail = ScriptedMail(broken={BEN})

    with pytest.raises(RuntimeError):
        await schedule.send_release_notes_once(mail)
    mail.broken.clear()
    await schedule.send_release_notes_once(mail)

    assert mail.sent == TEAM
    assert await ledger() == (team, [EVERYONE_HAS_IT])


async def test_a_stop_while_a_mail_is_in_flight_records_that_mail_and_the_next_start_mails_only_the_rest(shipped):
    team = await hq_team()
    mail = ScriptedMail(held=BEN)
    job = release_job(mail)
    await promptly(mail.holding.wait())

    job.cancel()
    mail.let_go.set()
    await promptly(asyncio.wait([job]))

    assert job.cancelled()
    assert mail.sent == [ANA, BEN]
    await schedule.send_release_notes_once(mail)
    await schedule.send_release_notes_once(mail)
    assert mail.sent == TEAM
    assert await ledger() == (team, [EVERYONE_HAS_IT])


async def test_a_release_another_worker_is_sending_is_left_to_it(shipped):
    await hq_team()
    mail = ScriptedMail()

    async with SessionFactory() as holder, exclusive_job(holder, LOCK_PREFIX + RELEASE) as held:
        assert held
        await schedule.send_release_notes_once(mail)
    assert mail.sent == []

    await schedule.send_release_notes_once(mail)
    assert mail.sent == TEAM


async def test_a_release_recorded_as_sent_before_each_person_was_recorded_is_never_sent_again(shipped):
    await hq_team()
    async with SessionFactory() as db:
        record_activity(db, None, SENT, practice_id=None, detail=f"{RELEASE}: 2 of 3")
        await db.commit()
    mail = ScriptedMail()

    await schedule.send_release_notes_once(mail)

    assert mail.sent == []


async def test_someone_who_joins_hq_after_everyone_had_the_release_does_not_get_it(shipped):
    await hq_team()
    mail = ScriptedMail()
    await schedule.send_release_notes_once(mail)

    await create_hq_user(LATE)
    await schedule.send_release_notes_once(mail)

    assert mail.sent == TEAM
