from datetime import timedelta

import pytest
from sqlalchemy import update

from app.core.db import SessionFactory
from app.models import Session, utcnow
from tests.api.membership_helpers import REFRESH, SAM, bearer, me, signed_in, switch, two_practices
from tests.builders import practice_with_member


def cookie(harness) -> str:
    return harness.client.cookies.get("bodha_refresh", **REFRESH)


async def call(harness, path: str, token: str, headers: dict[str, str] | None = None):
    harness.client.cookies.set("bodha_refresh", token, **REFRESH)
    return await harness.client.post(path, headers=headers or {})


async def refresh(harness, token: str):
    return await call(harness, "/api/auth/refresh", token)


async def change_sessions(**values) -> None:
    async with SessionFactory() as db:
        await db.execute(update(Session).values(**values))
        await db.commit()


async def test_a_page_that_never_got_the_new_token_renews_with_the_one_before_it(harness):
    await practice_with_member(harness, name="Sam Patel", email=SAM, role="coder")
    first = (await signed_in(harness, SAM)).refresh

    assert (await refresh(harness, first)).status_code == 200
    second = cookie(harness)
    for _ in range(2):
        assert (await refresh(harness, first)).status_code == 200
        assert cookie(harness) == second
    assert second != first
    assert (await refresh(harness, second)).status_code == 200


async def test_the_token_before_stops_working_after_a_minute_and_the_new_one_goes_on(harness):
    await practice_with_member(harness, name="Sam Patel", email=SAM, role="coder")
    first = (await signed_in(harness, SAM)).refresh
    assert (await refresh(harness, first)).status_code == 200
    second = cookie(harness)

    await change_sessions(rotated_at=utcnow() - timedelta(seconds=61))

    assert (await refresh(harness, first)).status_code == 401
    assert (await refresh(harness, second)).status_code == 200


@pytest.mark.parametrize("ended", ["expires_at", "last_used_at"])
async def test_the_token_before_never_renews_an_expired_or_idle_session(harness, ended):
    await practice_with_member(harness, name="Sam Patel", email=SAM, role="coder")
    first = (await signed_in(harness, SAM)).refresh
    assert (await refresh(harness, first)).status_code == 200

    await change_sessions(**{ended: utcnow() - timedelta(days=8)})

    assert (await refresh(harness, first)).status_code == 401


async def test_signing_out_with_either_token_ends_the_session_for_both(harness):
    await practice_with_member(harness, name="Sam Patel", email=SAM, role="coder")
    for signs_out in (0, 1):
        first = (await signed_in(harness, SAM)).refresh
        assert (await refresh(harness, first)).status_code == 200
        tokens = (first, cookie(harness))

        assert (await call(harness, "/api/auth/logout", tokens[signs_out])).status_code == 204

        assert [(await refresh(harness, token)).status_code for token in tokens] == [401, 401]


async def test_after_a_practice_switch_the_token_before_it_renews_into_the_new_practice(harness):
    both = await two_practices(harness)
    sam = await signed_in(harness, SAM)
    start = (await me(harness, sam.headers))["practice"]["id"]
    chosen = next(practice.id for practice in (both.lakeside, both.riverbend) if practice.id != start)

    assert (await switch(harness, sam, chosen)).status_code == 200
    switched = cookie(harness)
    renewed = await refresh(harness, sam.refresh)

    assert (renewed.status_code, renewed.json()["user"]["practice"]["id"]) == (200, chosen)
    assert cookie(harness) == switched
    assert (await refresh(harness, switched)).json()["user"]["practice"]["id"] == chosen


async def test_a_switch_can_use_the_token_a_renewal_just_replaced(harness):
    both = await two_practices(harness)
    sam = await signed_in(harness, SAM)
    assert (await refresh(harness, sam.refresh)).status_code == 200

    for practice in (both.lakeside, both.riverbend):
        switched = await switch(harness, sam, practice.id)
        assert switched.status_code == 200, switched.text
        assert (await me(harness, bearer(switched.json())))["practice"]["id"] == practice.id


async def test_devices_know_this_one_by_the_token_before_and_ending_it_ends_both(harness):
    await practice_with_member(harness, name="Sam Patel", email=SAM, role="coder")
    here = await signed_in(harness, SAM)
    renewed = await refresh(harness, here.refresh)
    second, headers = cookie(harness), bearer(renewed.json())
    harness.client.cookies.set("bodha_refresh", here.refresh, **REFRESH)
    listed = (await harness.client.get("/api/auth/sessions", headers=headers)).json()
    [current] = [row["id"] for row in listed if row["current"]]

    ended = await harness.client.delete(f"/api/auth/sessions/{current}", headers=headers)

    assert ended.status_code == 204, ended.text
    assert [(await refresh(harness, token)).status_code for token in (here.refresh, second)] == [401, 401]


async def test_signing_out_other_devices_with_the_token_before_keeps_this_one(harness):
    await practice_with_member(harness, name="Sam Patel", email=SAM, role="coder")
    other = (await signed_in(harness, SAM)).refresh
    here = await signed_in(harness, SAM)
    headers = bearer((await refresh(harness, here.refresh)).json())

    harness.client.cookies.set("bodha_refresh", here.refresh, **REFRESH)
    ended = await harness.client.post("/api/auth/sessions/end-others", headers=headers)

    assert ended.status_code == 204, ended.text
    assert (await refresh(harness, other)).status_code == 401
    assert (await refresh(harness, here.refresh)).status_code == 200
