from datetime import timedelta

from app.models import utcnow
from app.models.review_rounds import AGREED
from tests.api.inbox_helpers import ask_provider
from tests.api.quality_helpers import matching_report, read_lower_billed_note, read_note
from tests.api.request_rows import date_requests
from tests.api.review_helpers import read_note_for, review_settings
from tests.api.round_helpers import GREEN, check, draw
from tests.builders import invite_member, patient_named, practice_with_provider, sign_in

FIGURES = "/api/today/figures"
CODER = "cora@lakeside.example.com"


async def _week_of_notes(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    for index in (1, 2):
        await read_note(harness, practice, icd_catalog, index, matching_report())
    await read_lower_billed_note(harness, practice, icd_catalog, 3)
    asked = await read_note_for(harness, icd_catalog, practice, f"2026-11-25 - {patient_named(4)} - 99215 - Asked.pdf")
    await ask_provider(harness, practice.admin, asked)
    await date_requests(asked, asked_at=utcnow() - timedelta(hours=49))
    return practice


async def test_an_admin_sees_the_weeks_level_correct_share_the_samples_to_check_and_the_long_waits(
    harness, icd_catalog
):
    practice = await _week_of_notes(harness, icd_catalog)
    round_ = await draw(harness, practice, GREEN)

    figures = await harness.client.get(FIGURES, headers=practice.admin)

    assert figures.status_code == 200, figures.text
    assert figures.json() == {
        "level_correct_week": {"correct": 2, "read": 4},
        "samples": [{"level_group": "level_correct", "waiting": 2}, {"level_group": "billed_lower", "waiting": 0}],
        "long_wait": 1,
    }
    await check(harness, practice, round_["id"], round_["samples"][0]["note_id"], result=AGREED)
    assert (await harness.client.get(FIGURES, headers=practice.admin)).json()["samples"][0]["waiting"] == 1


async def test_insights_count_visits_by_the_same_level_groups_as_today(harness, icd_catalog):
    practice = await _week_of_notes(harness, icd_catalog)

    outcomes = (await harness.client.get("/api/insights?days=14", headers=practice.admin)).json()["outcomes"]
    share = (await harness.client.get(FIGURES, headers=practice.admin)).json()["level_correct_week"]

    levels = [outcomes[key] for key in ("matched", "billed_too_low", "billed_too_high")]
    assert levels == [2, 1, 1]
    assert (levels[0], sum(levels)) == (share["correct"], share["read"])
    assert outcomes["diagnosis_changes"] <= sum(levels)


async def test_a_coder_sees_only_the_samples_and_other_roles_are_refused(harness, icd_catalog):
    practice = await _week_of_notes(harness, icd_catalog)
    await invite_member(harness, practice, name="Cora Coder", email=CODER, role="coder")
    await invite_member(harness, practice, name="Bea Biller", email="bea@lakeside.example.com", role="biller")
    coder = await sign_in(harness.client, CODER)
    biller = await sign_in(harness.client, "bea@lakeside.example.com")

    seen = (await harness.client.get(FIGURES, headers=coder)).json()

    assert seen == {
        "level_correct_week": None,
        "samples": [{"level_group": "level_correct", "waiting": 0}, {"level_group": "billed_lower", "waiting": 0}],
        "long_wait": None,
    }
    assert (await harness.client.get(FIGURES, headers=biller)).status_code == 403


async def test_a_group_with_sampling_off_and_nothing_to_check_is_left_out(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    turned = await review_settings(harness, practice, ask_lower_acceptance=False, sample_percent_correct=0)
    assert turned.status_code == 200, turned.text

    figures = (await harness.client.get(FIGURES, headers=practice.admin)).json()

    assert figures == {
        "level_correct_week": {"correct": 0, "read": 0},
        "samples": [{"level_group": "billed_lower", "waiting": 0}],
        "long_wait": 0,
    }


async def test_a_voided_sample_leaves_its_round_and_is_no_longer_waiting_to_be_checked(harness, icd_catalog):
    practice = await _week_of_notes(harness, icd_catalog)
    round_ = await draw(harness, practice, GREEN)
    voided = round_["samples"][0]["note_id"]

    response = await harness.client.post(
        "/api/notes/void", headers=practice.admin, json={"note_ids": [voided], "reason": "Uploaded twice"}
    )

    assert response.status_code == 200, response.text
    assert (await harness.client.get(FIGURES, headers=practice.admin)).json()["samples"][0]["waiting"] == 1
