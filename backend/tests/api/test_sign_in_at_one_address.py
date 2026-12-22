from datetime import timedelta

import pytest
from sqlalchemy import delete, update

from app.core.db import SessionFactory
from app.models import Practice, RateEvent, Session, utcnow
from tests.api.membership_helpers import ENDED_ON, SAM, invited_by_riverbend, membership_of, signed_in
from tests.builders import PASSWORD, back_from_google, practice_with_member

LOGIN = "/api/auth/login"
NOTICE = "Google sign-in was added to your account"


async def _practice_with_sam(harness):
    return await practice_with_member(harness, name="Sam Patel", email=SAM, role="coder")


async def test_an_office_can_sign_in_more_than_thirty_times_from_one_address(harness):
    await _practice_with_sam(harness)
    for _ in range(4):
        await _attempts(harness, SAM, PASSWORD, 9, expected=200)
        await _forget_email_attempts()


async def _attempts(harness, email: str, password: str, times: int, *, expected: int) -> None:
    for _ in range(times):
        answered = await harness.client.post(LOGIN, json={"email": email, "password": password})
        assert answered.status_code == expected, answered.text


async def _forget_email_attempts() -> None:
    async with SessionFactory() as db:
        await db.execute(delete(RateEvent).where(RateEvent.bucket == "login_email"))
        await db.commit()


async def test_thirty_refused_sign_ins_from_one_address_still_stop_the_next(harness):
    await _practice_with_sam(harness)
    for person in range(30):
        await _attempts(harness, f"nobody{person}@lakeside.example.com", "wrong-password-0", 1, expected=401)

    await _attempts(harness, SAM, PASSWORD, 1, expected=429)


async def test_the_first_google_sign_in_to_an_account_in_use_is_told_to_the_person_once(harness):
    await _practice_with_sam(harness)
    harness.google.returns("code-sam", subject="google-sam", email=SAM, name="Sam Patel")

    for _ in range(2):
        assert (await back_from_google(harness, "code-sam")).status_code == 302

    told = [to for to, body in harness.messenger.sent if "signed in to with Google for the first time" in body]
    assert told == [SAM]
    assert harness.messenger.subjects.count(NOTICE) == 1


@pytest.mark.parametrize(("away", "expected"), [(44, 200), (46, 401)])
async def test_a_closed_browser_is_signed_out_after_the_limit_the_practice_chose(harness, away, expected):
    practice = await _practice_with_sam(harness)
    await signed_in(harness, SAM)
    async with SessionFactory() as db:
        await db.execute(update(Practice).where(Practice.id == practice.id).values(idle_minutes=30))
        await db.execute(update(Session).values(last_used_at=utcnow() - timedelta(minutes=away)))
        await db.commit()

    renewed = await harness.client.post("/api/auth/refresh")

    assert renewed.status_code == expected
    if expected == 401:
        assert renewed.json()["message"] == "signed out after inactivity"


async def test_an_invitation_to_a_practice_whose_plan_ended_stays_open(harness):
    both = await invited_by_riverbend(harness)
    sam = await signed_in(harness, SAM)
    async with SessionFactory() as db:
        await db.execute(update(Practice).where(Practice.id == both.riverbend.id).values(renews_on=ENDED_ON))
        await db.commit()

    path = f"/api/auth/invitations/{both.riverbend.id}/accept"
    refused = await harness.client.post(path, headers=sam.headers)

    assert (refused.status_code, refused.json()["error"]) == (403, "plan_ended")
    assert (await membership_of(both.sam_id, both.riverbend.id)).status == "invited"
