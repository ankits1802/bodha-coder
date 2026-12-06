from datetime import datetime
from zoneinfo import ZoneInfo

from tests.api.quality_helpers import matching_report, read_note
from tests.api.review_helpers import review_settings
from tests.builders import invite_member, practice_with_provider, sign_in

ROUNDS = "/api/rounds"
AGREEMENT = "/api/quality/rounds"
NO_RATE = {"successes": 0, "trials": 0, "value": None, "low": None, "high": None}


async def _checked_round(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    for index in range(1, 8):
        await read_note(harness, practice, icd_catalog, index, matching_report())
    assert (
        await review_settings(harness, practice, ask_lower_acceptance=False, sample_pass_percent=50)
    ).status_code == 200
    drawn = await harness.client.post(ROUNDS, headers=practice.admin, json={"level_group": "level_correct"})
    round_ = drawn.json()["round"]
    [missed, *rest] = [sample["note_id"] for sample in round_["samples"]]
    for note_id, result in [(missed, "changed"), *((note_id, "agreed") for note_id in rest)]:
        checked = await harness.client.post(
            f"{ROUNDS}/{round_['id']}/samples/{note_id}", headers=practice.admin, json={"result": result}
        )
        assert checked.status_code == 200, checked.text
    return practice, len(rest)


async def test_each_group_shows_its_rounds_and_how_often_the_checked_samples_were_right(harness, icd_catalog):
    practice, right = await _checked_round(harness, icd_catalog)

    response = await harness.client.get(AGREEMENT, headers=practice.admin)

    assert response.status_code == 200, response.text
    green, orange = response.json()["groups"]
    assert {key: green[key] for key in ("level_group", "rounds", "checked", "right", "not_right")} == {
        "level_group": "level_correct",
        "rounds": 1,
        "checked": right + 1,
        "right": right,
        "not_right": 1,
    }
    assert (green["agreement"]["successes"], green["agreement"]["trials"]) == (right, right + 1)
    assert green["agreement"]["low"] < right / (right + 1) < green["agreement"]["high"]
    assert orange == {
        "level_group": "billed_lower",
        "rounds": 0,
        "checked": 0,
        "right": 0,
        "not_right": 0,
        "agreement": NO_RATE,
    }


async def test_rounds_drawn_outside_the_dates_are_not_counted(harness, icd_catalog):
    practice, _ = await _checked_round(harness, icd_catalog)

    response = await harness.client.get(
        AGREEMENT, headers=practice.admin, params={"from": "2026-01-01", "to": "2026-01-31"}
    )

    assert response.json()["from"] == "2026-01-01" and response.json()["to"] == "2026-01-31"
    assert [group["rounds"] for group in response.json()["groups"]] == [0, 0]


async def test_without_dates_the_last_ninety_days_to_today_are_shown(harness):
    practice = await practice_with_provider(harness)
    today = datetime.now(ZoneInfo("America/Chicago")).date()

    body = (await harness.client.get(AGREEMENT, headers=practice.admin)).json()

    assert body["to"] == today.isoformat()
    assert (today - datetime.fromisoformat(body["from"]).date()).days == 89


async def test_dates_out_of_order_are_refused_and_a_coder_cannot_read_the_agreement(harness):
    practice = await practice_with_provider(harness)
    await invite_member(harness, practice, name="Cora Coder", email="cora@lakeside.example.com", role="coder")
    coder = await sign_in(harness.client, "cora@lakeside.example.com")

    backwards = await harness.client.get(
        AGREEMENT, headers=practice.admin, params={"from": "2026-05-02", "to": "2026-05-01"}
    )
    refused = await harness.client.get(AGREEMENT, headers=coder)

    assert (backwards.status_code, refused.status_code) == (422, 403)
