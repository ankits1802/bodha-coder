from __future__ import annotations

from datetime import date

from sqlalchemy import select, update

from app.core.db import SessionFactory
from app.models import RemittanceLine
from app.services.remittance_outcomes import DEFAULT_APPEAL_DAYS, line_appeal_by
from tests.api.payer_helpers import add_payer
from tests.api.remittance_helpers import BODY, era, post_era, three_notes
from tests.builders import maintenance, practice_with_provider

PAID_ON = date(2026, 11, 24)
DENIED_CI = "CLP*{denied}*4*150*0*0*CI*PCN0003~"
UNMATCHED_CI = "CLP*ACCT9999*4*90*0*0*CI*PCN0004~"


async def _uploaded(harness):
    practice = await practice_with_provider(harness)
    reyes, _, lindqvist = await three_notes(harness, practice)
    remittance_id = (await post_era(harness, practice.admin, era(reyes, lindqvist))).json()["ids"][0]
    return practice, remittance_id


async def _lines(harness, practice, remittance_id) -> list[dict]:
    response = await harness.client.get(f"/api/remittances/{remittance_id}", headers=practice.admin)
    assert response.status_code == 200, response.text
    return response.json()["lines"]


async def _save_windows(harness, practice, days: dict[str, int]) -> dict[str, int]:
    saved = await harness.client.put("/api/remittances/appeal-days", headers=practice.admin, json={"days": days})
    assert saved.status_code == 200, saved.text
    return saved.json()


async def _next_appeal_by(harness, practice) -> str | None:
    listing = (await harness.client.get("/api/remittances", headers=practice.admin)).json()
    return listing["items"][0]["next_appeal_by"]


async def test_appeal_dates_move_when_the_appeal_windows_change(harness):
    practice, remittance_id = await _uploaded(harness)
    before = await _lines(harness, practice, remittance_id)
    assert [(line["status"], line["appeal_by"]) for line in before] == [
        ("downcoded", "2027-03-24"),
        ("paid_as_billed", None),
        ("denied", "2027-05-23"),
        ("unmatched", "2027-05-23"),
    ]

    saved = await _save_windows(harness, practice, {"medicare": 90, "medicare_advantage": 65, "commercial": 30})
    assert saved == {"commercial": 30, "medicare": 90, "medicare_advantage": 65, "medicaid": 180, "other": 180}

    after = await _lines(harness, practice, remittance_id)
    assert [(line["status"], line["appeal_by"]) for line in after] == [
        ("downcoded", "2027-02-22"),
        ("paid_as_billed", None),
        ("denied", "2026-12-24"),
        ("unmatched", "2026-12-24"),
    ]
    assert await _next_appeal_by(harness, practice) == "2026-12-24"
    draft = await harness.client.get(f"/api/remittances/lines/{after[0]['id']}/appeal", headers=practice.admin)
    assert draft.json()["appeal_by"] == "2027-02-22"


async def test_a_line_keeps_the_plan_type_and_no_stored_date(harness):
    await _uploaded(harness)
    async with SessionFactory() as db:
        columns = (RemittanceLine.status, RemittanceLine.appeal_plan_type, RemittanceLine.appeal_by)
        stored = {status: (plan_type, appeal_by) for status, plan_type, appeal_by in await db.execute(select(*columns))}
    assert stored == {
        "downcoded": ("medicare", None),
        "paid_as_billed": (None, None),
        "denied": ("commercial", None),
        "unmatched": ("commercial", None),
    }


async def test_a_line_stored_before_plan_types_keeps_its_stored_date(harness):
    practice, remittance_id = await _uploaded(harness)
    async with SessionFactory() as db:
        await maintenance(db)
        await db.execute(
            update(RemittanceLine)
            .where(RemittanceLine.status == "denied")
            .values(appeal_plan_type=None, appeal_by=date(2026, 12, 1))
        )
        await db.commit()
    await _save_windows(harness, practice, {"commercial": 30})

    lines = await _lines(harness, practice, remittance_id)
    assert [(line["status"], line["appeal_by"]) for line in lines] == [
        ("downcoded", "2027-03-24"),
        ("paid_as_billed", None),
        ("denied", "2026-12-01"),
        ("unmatched", "2026-12-24"),
    ]
    assert await _next_appeal_by(harness, practice) == "2026-12-01"


def test_the_appeal_date_is_the_payment_date_plus_the_current_window():
    windows = {**DEFAULT_APPEAL_DAYS, "medicaid": 365}
    assert line_appeal_by(PAID_ON, "medicaid", None, windows) == date(2027, 11, 24)
    assert line_appeal_by(PAID_ON, "medicare", date(2026, 1, 1), windows) == date(2027, 3, 24)
    assert line_appeal_by(PAID_ON, None, date(2027, 1, 15), windows) == date(2027, 1, 15)
    assert line_appeal_by(PAID_ON, None, None, windows) is None


async def _filed(harness, practice, notes: tuple[str, str, str], body: str) -> list[dict]:
    reyes, _, lindqvist = notes
    uploaded = await post_era(harness, practice.admin, era(reyes, lindqvist, body=body))
    assert uploaded.status_code == 200, uploaded.text
    return await _lines(harness, practice, uploaded.json()["ids"][0])


async def test_a_medicare_advantage_denial_gets_the_medicare_advantage_window(harness):
    practice = await practice_with_provider(harness)
    notes = await three_notes(harness, practice)

    lines = await _filed(harness, practice, notes, BODY.replace(DENIED_CI, DENIED_CI.replace("*CI*", "*16*")))
    assert [(line["status"], line["appeal_by"]) for line in lines] == [
        ("downcoded", "2027-03-24"),
        ("paid_as_billed", None),
        ("denied", "2027-01-23"),
        ("unmatched", "2027-05-23"),
    ]


async def test_the_visit_payor_sets_the_plan_type_before_the_payor_named_in_the_file(harness):
    practice = await practice_with_provider(harness)
    notes = await three_notes(harness, practice)
    await add_payer(harness, practice, "Acme Health Plan", "commercial")
    advantage = await add_payer(harness, practice, "Sunrise Advantage", "medicare_advantage")
    chosen = await harness.client.put(f"/api/notes/{notes[2]}/payer", headers=practice.admin, json={"payer": advantage})
    assert chosen.status_code == 200, chosen.text

    lines = await _filed(harness, practice, notes, BODY.replace(DENIED_CI, DENIED_CI.replace("*CI*", "*12*")))
    assert [(line["status"], line["appeal_by"]) for line in lines][2:] == [
        ("denied", "2027-01-23"),
        ("unmatched", "2027-05-23"),
    ]


async def test_a_line_whose_plan_type_is_unknown_gets_the_shortest_window(harness):
    practice = await practice_with_provider(harness)
    notes = await three_notes(harness, practice)
    body = BODY.replace(UNMATCHED_CI, UNMATCHED_CI.replace("*CI*", "*12*"))

    lines = await _filed(harness, practice, notes, body)
    assert (lines[3]["status"], lines[3]["appeal_by"]) == ("unmatched", "2027-01-23")

    await _save_windows(harness, practice, {"medicaid": 45})
    after = await _lines(harness, practice, (await _remittance_ids(harness, practice))[0])
    assert [(line["status"], line["appeal_by"]) for line in after] == [
        ("downcoded", "2027-03-24"),
        ("paid_as_billed", None),
        ("denied", "2027-05-23"),
        ("unmatched", "2027-01-08"),
    ]
    assert await _next_appeal_by(harness, practice) == "2027-01-08"
    draft = await harness.client.get(f"/api/remittances/lines/{after[3]['id']}/appeal", headers=practice.admin)
    assert draft.status_code == 200, draft.text
    assert draft.json()["appeal_by"] == "2027-01-08"


async def _remittance_ids(harness, practice) -> list[str]:
    listing = (await harness.client.get("/api/remittances", headers=practice.admin)).json()
    return [item["id"] for item in listing["items"]]
