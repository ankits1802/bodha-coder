import time

import pyotp
from sqlalchemy import update

from app.core.db import SessionFactory
from app.models import User
from app.scripts.clear_two_step import clear, main
from tests.api.membership_helpers import SAM, access_log, two_practices
from tests.api.test_two_step_security import HQ, bearer, login, recover, set_up_two_step, unused_code_count
from tests.builders import create_hq_user

NEW_PHONE = "/api/auth/mfa/new-phone"
REASON = "video call, ticket 5120"


async def start(harness, recovery_code: str, email: str = HQ):
    challenge = await login(harness, email)
    body = {"mfa_token": challenge["mfa_token"], "recovery_code": recovery_code}
    return await harness.client.post(NEW_PHONE, json=body)


async def verify(harness, mfa_token: str, code: str):
    return await harness.client.post("/api/auth/mfa/verify", json={"mfa_token": mfa_token, "code": code})


async def new_secret(harness, mfa_token: str) -> str:
    setup = await harness.client.post("/api/auth/mfa/setup", json={"mfa_token": mfa_token})
    assert setup.status_code == 200, setup.text
    return setup.json()["secret"]


async def test_a_recovery_code_sets_up_a_new_phone_with_new_codes_and_ends_other_sessions(harness):
    await create_hq_user()
    old_secret, _, codes = await set_up_two_step(harness)
    elsewhere = bearer((await recover(harness, codes[0])).json())

    started = await start(harness, codes[1])
    assert (started.status_code, started.json()["mfa"]) == (200, "setup")
    secret = await new_secret(harness, started.json()["mfa_token"])
    verified = await verify(harness, started.json()["mfa_token"], pyotp.TOTP(secret).now())

    assert verified.status_code == 200, verified.text
    assert secret != old_secret
    assert len(verified.json()["recovery_codes"]) == 10
    assert (await harness.client.get("/api/auth/me", headers=elsewhere)).status_code == 401
    assert (await harness.client.get("/api/auth/me", headers=bearer(verified.json()))).status_code == 200
    assert (await recover(harness, codes[2])).status_code == 401
    ahead = time.time() + 30
    old_phone = await verify(harness, (await login(harness))["mfa_token"], pyotp.TOTP(old_secret).at(ahead))
    new_phone = await verify(harness, (await login(harness))["mfa_token"], pyotp.TOTP(secret).at(ahead))
    assert (old_phone.status_code, new_phone.status_code) == (401, 200)


async def test_the_old_phone_works_until_the_new_one_is_confirmed(harness):
    await create_hq_user()
    old_secret, _, codes = await set_up_two_step(harness)
    started = (await start(harness, codes[0])).json()
    secret = await new_secret(harness, started["mfa_token"])

    wrong = await verify(harness, started["mfa_token"], pyotp.TOTP(secret).at(time.time() + 600))
    old_phone = await verify(harness, (await login(harness))["mfa_token"], pyotp.TOTP(old_secret).at(time.time() + 30))

    assert (wrong.status_code, old_phone.status_code) == (401, 200)
    assert await unused_code_count(HQ) == 9


async def test_a_new_phone_needs_an_unused_recovery_code(harness):
    await create_hq_user()
    _, _, codes = await set_up_two_step(harness)
    assert (await recover(harness, codes[0])).status_code == 200
    challenge = await login(harness)

    used = await start(harness, codes[0])
    skipped = await harness.client.post("/api/auth/mfa/setup", json={"mfa_token": challenge["mfa_token"]})

    assert (used.status_code, used.json()["message"]) == (401, "that recovery code is not correct")
    assert (skipped.status_code, skipped.json()["message"]) == (422, "two-step verification is already set up")


async def test_support_clears_two_step_for_someone_no_admin_can_reset(harness):
    await create_hq_user()
    _, _, codes = await set_up_two_step(harness)
    signed_in = bearer((await recover(harness, codes[0])).json())

    status, _ = await clear(HQ, "hq", REASON)
    again = await clear(HQ, "hq", REASON)

    assert status == 0
    assert again == (1, "two-step verification is not on for this account")
    assert (await harness.client.get("/api/auth/me", headers=signed_in)).status_code == 401
    assert await unused_code_count(HQ) == 0
    assert (await login(harness))["mfa"] == "setup"


async def test_clearing_two_step_is_written_in_each_practice_of_the_person(harness):
    both = await two_practices(harness)
    async with SessionFactory() as db:
        await db.execute(update(User).where(User.email == SAM).values(mfa_enabled=True))
        await db.commit()

    status, line = await clear(SAM, "practice", REASON)

    assert (status, SAM in line) == (0, False)
    for admin in (both.lakeside.admin, both.riverbend.admin):
        entries = [(entry["action"], entry["detail"]) for entry in await access_log(harness, admin)]
        assert ("two-step turned off", f"by Bodha support: {REASON}") in entries


async def test_the_script_needs_an_account_a_realm_and_a_reason(harness, capsys):
    assert main([]) == 2
    assert capsys.readouterr().err.startswith("usage: python -m app.scripts.clear_two_step")
    assert await clear(HQ, "hq", " ") == (1, "give the reason and how the person was identified")
    assert await clear(HQ, "staff", REASON) == (1, "choose one of hq, practice")
    assert await clear(HQ, "hq", REASON) == (1, "no account uses that email there")
