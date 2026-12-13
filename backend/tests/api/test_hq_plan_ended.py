from datetime import timedelta

from sqlalchemy import update

from app.core.calendar import today_in, zone_named
from app.core.db import SessionFactory
from app.models import Practice
from tests.builders import create_hq_user, sign_in

ZONE = "Pacific/Kiritimati"


async def _practice(harness, hq: dict[str, str], name: str, ends_in_days: int) -> str:
    created = await harness.client.post(
        "/api/hq/practices",
        headers=hq,
        json={
            "name": name,
            "admin_name": "Practice Admin",
            "admin_email": f"admin@{name.lower()}.example.com",
            "plan": "per_chart",
            "seats": 5,
            "time_zone": ZONE,
        },
    )
    assert created.status_code == 200, created.text
    practice_id = created.json()["id"]
    renews_on = today_in(zone_named(ZONE)) + timedelta(days=ends_in_days)
    async with SessionFactory() as db:
        await db.execute(update(Practice).where(Practice.id == practice_id).values(renews_on=renews_on))
        await db.commit()
    return practice_id


async def test_a_plan_is_live_through_its_renewal_day_in_the_practice_zone_and_ended_the_day_after(harness):
    await create_hq_user()
    hq = await sign_in(harness.client, "hq@bodha.example.com")
    await _practice(harness, hq, "Lastday", 0)
    await _practice(harness, hq, "Dayafter", -1)
    await _practice(harness, hq, "Tomorrow", 1)

    rows = (await harness.client.get("/api/hq/practices", headers=hq)).json()
    assert {row["name"]: (row["status"], row["plan_ended"]) for row in rows} == {
        "Dayafter": ("active", True),
        "Lastday": ("active", False),
        "Tomorrow": ("active", False),
    }
    overview = (await harness.client.get("/api/hq/overview", headers=hq)).json()
    assert overview["practices"] == 2
