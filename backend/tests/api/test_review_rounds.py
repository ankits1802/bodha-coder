from tests.api.quality_helpers import matching_report, read_note
from tests.api.review_helpers import note_detail, review_settings
from tests.builders import practice_with_provider

ROUNDS = "/api/rounds"
GREEN = {"level_group": "level_correct"}


async def _green_notes(harness, icd_catalog, count: int):
    practice = await practice_with_provider(harness)
    ids = [await read_note(harness, practice, icd_catalog, index, matching_report()) for index in range(1, count + 1)]
    return practice, ids


async def _check(harness, practice, round_id: str, note_id: str, *, agreed: bool):
    checked = await harness.client.post(
        f"{ROUNDS}/{round_id}/samples/{note_id}", headers=practice.admin, json={"agreed": agreed}
    )
    assert checked.status_code == 200, checked.text
    return checked.json()


async def test_a_round_samples_at_least_five_and_one_click_approves_the_rest(harness, icd_catalog):
    practice, ids = await _green_notes(harness, icd_catalog, 7)
    view = (await harness.client.get(f"{ROUNDS}/level_correct", headers=practice.admin)).json()
    assert (view["waiting"], view["percent"], view["round"]) == (7, 5, None)

    drawn = (await harness.client.post(ROUNDS, headers=practice.admin, json=GREEN)).json()
    round_ = drawn["round"]
    assert (round_["status"], round_["notes"], drawn["waiting"]) == ("checking", 7, 0)
    assert 5 <= len(round_["samples"]) <= 7 and all(sample["assigned_to"] for sample in round_["samples"])
    assert (await harness.client.post(f"{ROUNDS}/{round_['id']}/approve", headers=practice.admin)).status_code == 409
    for sample in round_["samples"]:
        checked = await _check(harness, practice, round_["id"], sample["note_id"], agreed=True)
    assert checked["round"]["status"] == "approvable"

    approved = await harness.client.post(f"{ROUNDS}/{round_['id']}/approve", headers=practice.admin)

    assert approved.json() == {"approved": sorted(ids), "skipped": [], "more": False}
    for note_id in ids:
        assert (await note_detail(harness, practice, note_id))["note"]["status"] == "approved"
    assert (await harness.client.get(f"{ROUNDS}/level_correct", headers=practice.admin)).json()["round"] is None


async def test_a_note_marked_not_right_stays_out_of_the_round_when_the_sample_still_passes(harness, icd_catalog):
    practice, ids = await _green_notes(harness, icd_catalog, 7)
    assert (
        await review_settings(harness, practice, ask_lower_acceptance=False, sample_pass_percent=50)
    ).status_code == 200
    round_ = (await harness.client.post(ROUNDS, headers=practice.admin, json=GREEN)).json()["round"]
    [missed, *rest] = [sample["note_id"] for sample in round_["samples"]]

    await _check(harness, practice, round_["id"], missed, agreed=False)
    for note_id in rest:
        checked = await _check(harness, practice, round_["id"], note_id, agreed=True)
    approved = (await harness.client.post(f"{ROUNDS}/{round_['id']}/approve", headers=practice.admin)).json()

    assert checked["round"]["status"] == "approvable"
    assert approved["approved"] == sorted(note_id for note_id in ids if note_id != missed)
    assert (await note_detail(harness, practice, missed))["note"]["status"] == "ready"
    assert (await harness.client.get(f"{ROUNDS}/level_correct", headers=practice.admin)).json()["waiting"] == 0


async def test_a_sample_below_the_pass_mark_is_widened_once_then_left_for_one_by_one_review(harness, icd_catalog):
    practice, _ = await _green_notes(harness, icd_catalog, 7)
    round_ = (await harness.client.post(ROUNDS, headers=practice.admin, json=GREEN)).json()["round"]
    first = [sample["note_id"] for sample in round_["samples"]]

    await _check(harness, practice, round_["id"], first[0], agreed=False)
    for note_id in first[1:]:
        view = await _check(harness, practice, round_["id"], note_id, agreed=True)
    while view["round"] is not None and any(sample["result"] is None for sample in view["round"]["samples"]):
        pending = next(sample for sample in view["round"]["samples"] if sample["result"] is None)
        view = await _check(harness, practice, round_["id"], pending["note_id"], agreed=True)

    assert view["round"] is None
    assert view["waiting"] == 0


async def test_with_sampling_off_there_is_no_round_to_draw(harness, icd_catalog):
    practice, _ = await _green_notes(harness, icd_catalog, 1)
    assert (
        await review_settings(harness, practice, ask_lower_acceptance=False, sample_percent_correct=0)
    ).status_code == 200

    refused = await harness.client.post(ROUNDS, headers=practice.admin, json=GREEN)

    assert (refused.status_code, refused.json()["message"]) == (
        409,
        "sampling is off for this group; approve the notes one by one",
    )
