import asyncio

import pytest
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import DBAPIError

from app.core.db import SessionFactory, is_lock_conflict
from app.core.errors import Conflict
from app.models import Practice as PracticeRow
from app.models import Provider
from app.services.plan_limits import ensure_provider_room, ensure_user_room
from tests.api.billing_helpers import add_provider, practice_on_plan, send_event, stripe_state
from tests.builders import Practice, accept_invite

CSV_HEADER = "name,credential,email\n"
SHORT_WAIT = text("SET LOCAL lock_timeout = '200ms'")


async def invite(harness, practice: Practice, number: int):
    body = {"name": f"Member {number}", "email": f"member{number}@lakeside.example.com", "role": "coder"}
    return await harness.client.post("/api/team", headers=practice.admin, json=body)


async def provider_count(practice_id: str) -> int:
    async with SessionFactory() as db:
        return (
            await db.scalar(select(func.count()).select_from(Provider).where(Provider.practice_id == practice_id)) or 0
        )


async def change_practice(practice_id: str, **values: object) -> None:
    async with SessionFactory() as db:
        await db.execute(update(PracticeRow).where(PracticeRow.id == practice_id).values(**values))
        await db.commit()


async def test_a_trial_takes_two_active_providers_and_names_the_limit(harness):
    practice = await practice_on_plan(harness, "trial")
    for _ in range(2):
        assert (await add_provider(harness, practice)).status_code == 200
    refused = await add_provider(harness, practice)
    assert (refused.status_code, refused.json()["message"]) == (409, "the Trial plan allows up to 2 active providers")
    assert (await add_provider(harness, practice, active=False)).status_code == 200


async def test_an_import_over_the_limit_adds_nobody(harness):
    practice = await practice_on_plan(harness, "trial")
    rows = "".join(f"Provider {number},MD,p{number}@clinic.example.com\n" for number in range(3))
    refused = await harness.client.post(
        "/api/providers/import", headers=practice.admin, json={"csv": CSV_HEADER + rows}
    )
    assert (refused.status_code, refused.json()["message"]) == (409, "the Trial plan allows up to 2 active providers")
    assert await provider_count(practice.id) == 0


async def test_a_practice_paying_per_chart_has_no_provider_limit(harness):
    practice = await practice_on_plan(harness, "per_chart")
    rows = "".join(f"Provider {number},MD,p{number}@clinic.example.com\n" for number in range(60))
    imported = await harness.client.post(
        "/api/providers/import", headers=practice.admin, json={"csv": CSV_HEADER + rows}
    )
    assert (imported.status_code, imported.json()) == (200, {"imported": 60})


async def test_a_trial_takes_five_users(harness):
    practice = await practice_on_plan(harness, "trial", seats=10)
    for number in range(4):
        assert (await invite(harness, practice, number)).status_code == 200
    refused = await invite(harness, practice, 4)
    assert (refused.status_code, refused.json()["message"]) == (409, "the Trial plan allows up to 5 users")


async def test_seats_set_by_hq_still_cap_a_practice_without_a_subscription(harness):
    practice = await practice_on_plan(harness, "per_chart", seats=2)
    assert (await invite(harness, practice, 1)).status_code == 200
    refused = await invite(harness, practice, 2)
    assert (refused.status_code, refused.json()["message"]) == (409, "all seats are in use")


async def test_a_paying_practice_follows_its_plan_rather_than_its_seats(harness):
    practice = await practice_on_plan(harness, "per_chart", seats=2)
    await send_event(harness, "evt_1", stripe_state(practice.id))
    for number in range(3):
        assert (await invite(harness, practice, number)).status_code == 200


async def test_unblocking_a_member_counts_against_the_limit(harness):
    practice = await practice_on_plan(harness, "trial", seats=2)
    first = (await invite(harness, practice, 1)).json()["id"]
    await accept_invite(harness)
    path = f"/api/team/{first}"
    assert (await harness.client.patch(path, headers=practice.admin, json={"blocked": True})).status_code == 204
    assert (await invite(harness, practice, 2)).status_code == 200
    refused = await harness.client.patch(path, headers=practice.admin, json={"blocked": False})
    assert (refused.status_code, refused.json()["message"]) == (409, "all seats are in use")


async def test_a_second_provider_room_check_waits_until_the_first_add_ends(harness):
    practice = await practice_on_plan(harness, "trial")

    async with SessionFactory() as first, SessionFactory() as second:
        await ensure_provider_room(first, await first.get_one(PracticeRow, practice.id), 1)
        await second.execute(SHORT_WAIT)
        with pytest.raises(DBAPIError) as waited:
            await ensure_provider_room(second, await second.get_one(PracticeRow, practice.id), 1)
        assert is_lock_conflict(waited.value)


async def test_a_second_user_room_check_waits_until_the_first_add_ends(harness):
    practice = await practice_on_plan(harness, "trial")

    async with SessionFactory() as first, SessionFactory() as second:
        await ensure_user_room(first, await first.get_one(PracticeRow, practice.id))
        await second.execute(SHORT_WAIT)
        with pytest.raises(DBAPIError) as waited:
            await ensure_user_room(second, await second.get_one(PracticeRow, practice.id))
        assert is_lock_conflict(waited.value)


async def test_the_user_room_check_compares_the_seats_it_reads_under_the_lock(harness):
    practice = await practice_on_plan(harness, "per_chart", seats=2)

    async with SessionFactory() as db:
        loaded = await db.get_one(PracticeRow, practice.id)
        await change_practice(practice.id, seats=1)
        with pytest.raises(Conflict) as refused:
            await ensure_user_room(db, loaded)

    assert refused.value.message == "all seats are in use"


async def test_the_provider_room_check_follows_the_plan_it_reads_under_the_lock(harness):
    practice = await practice_on_plan(harness, "per_chart")
    for _ in range(2):
        assert (await add_provider(harness, practice)).status_code == 200

    async with SessionFactory() as db:
        loaded = await db.get_one(PracticeRow, practice.id)
        await change_practice(practice.id, plan="trial")
        with pytest.raises(Conflict) as refused:
            await ensure_provider_room(db, loaded, 1)

    assert refused.value.message == "the Trial plan allows up to 2 active providers"


async def test_two_providers_added_at_once_stay_within_the_trial(harness):
    practice = await practice_on_plan(harness, "trial")
    assert (await add_provider(harness, practice)).status_code == 200

    replies = await asyncio.gather(add_provider(harness, practice), add_provider(harness, practice))

    assert sorted(reply.status_code for reply in replies) == [200, 409], [reply.text for reply in replies]
    assert await provider_count(practice.id) == 2


async def test_two_people_invited_at_once_stay_within_the_trial(harness):
    practice = await practice_on_plan(harness, "trial")
    for number in range(3):
        assert (await invite(harness, practice, number)).status_code == 200

    replies = await asyncio.gather(invite(harness, practice, 3), invite(harness, practice, 4))

    assert sorted(reply.status_code for reply in replies) == [200, 409], [reply.text for reply in replies]
