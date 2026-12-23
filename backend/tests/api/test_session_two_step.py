from __future__ import annotations

import pyotp
import pytest
from sqlalchemy import update

from app.adapters.message_errors import MessageNotSent
from app.core.db import SessionFactory
from app.core.security import seal_mfa_secret
from app.models import Session, User
from tests.api.membership_helpers import REFRESH, SAM, Person, bearer, signed_in, switch, two_practices
from tests.api.sso_helpers import sessions_of
from tests.builders import pass_two_step


async def _renew(harness, person: Person):
    harness.client.cookies.set("bodha_refresh", person.refresh, **REFRESH)
    return await harness.client.post("/api/auth/refresh")


async def _set_up(harness, mfa_token: str) -> dict:
    begun = await harness.client.post("/api/auth/mfa/setup", json={"mfa_token": mfa_token})
    assert begun.status_code == 200, begun.text
    return await pass_two_step(harness.client, SAM, mfa_token, begun.json()["secret"])


async def _two_step_on(user_id: str) -> None:
    async with SessionFactory() as db:
        secret = seal_mfa_secret(pyotp.random_base32())
        await db.execute(update(User).where(User.id == user_id).values(mfa_enabled=True, mfa_secret=secret))
        await db.commit()


async def _marked(user_id: str, passed: bool | None) -> None:
    async with SessionFactory() as db:
        await db.execute(update(Session).where(Session.user_id == user_id).values(two_step_passed=passed))
        await db.commit()


async def test_setting_up_two_step_keeps_only_the_session_that_set_it_up_and_emails_the_person(harness):
    both = await two_practices(harness, riverbend_role="compliance")
    elsewhere = await signed_in(harness, SAM)
    here = await signed_in(harness, SAM)
    challenge = (await switch(harness, here, both.riverbend.id)).json()

    passed = await _set_up(harness, challenge["mfa_token"])

    kept = Person(bearer(passed), harness.client.cookies.get("bodha_refresh", **REFRESH))
    assert harness.messenger.sent[-1][0] == SAM
    assert harness.messenger.subjects[-1] == "Two-step verification was turned on"
    live = [session for session in await sessions_of(both.sam_id) if session.revoked_at is None]
    assert [(session.practice_id, session.two_step_passed) for session in live] == [(both.riverbend.id, True)]
    assert (await harness.client.get("/api/auth/me", headers=kept.headers)).status_code == 200
    assert [(await _renew(harness, person)).status_code for person in (elsewhere, here, kept)] == [401, 401, 200]


async def test_two_step_is_set_up_even_when_the_email_about_it_cannot_be_sent(harness, monkeypatch):
    both = await two_practices(harness, riverbend_role="compliance")
    challenge = (await switch(harness, await signed_in(harness, SAM), both.riverbend.id)).json()

    async def unsent(to: str, **_: object) -> None:
        raise MessageNotSent("the mail service did not answer")

    monkeypatch.setattr(harness.messenger, "email", unsent)

    assert len((await _set_up(harness, challenge["mfa_token"]))["recovery_codes"]) == 10


@pytest.mark.parametrize(("passed", "renewed"), [(True, 200), (False, 401), (None, 200)])
async def test_a_session_is_renewed_by_what_it_recorded_and_an_earlier_one_goes_on(harness, passed, renewed):
    both = await two_practices(harness)
    sam = await signed_in(harness, SAM)
    await _two_step_on(both.sam_id)
    await _marked(both.sam_id, passed)

    assert (await _renew(harness, sam)).status_code == renewed


async def test_a_switch_asks_for_the_code_when_the_session_did_not_pass_two_step(harness):
    both = await two_practices(harness)
    sam = await signed_in(harness, SAM)
    await _two_step_on(both.sam_id)

    switched = await switch(harness, sam, both.riverbend.id)

    assert (switched.status_code, switched.json().get("mfa")) == (200, "verify")
