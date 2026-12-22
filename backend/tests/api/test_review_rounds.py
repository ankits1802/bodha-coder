from datetime import UTC, datetime, time

from sqlalchemy import select, update

from app.ai.contracts import UnverifiedQuote
from app.core.calendar import zone_named
from app.core.db import SessionFactory
from app.models import Activity, Note, Practice
from app.models.review_rounds import AGREED, CHANGED, ReviewRound, RoundNote
from app.services.daily_rounds import draw_daily_rounds
from app.services.placement import refresh_placement
from tests.api.quality_helpers import matching_report, read_note
from tests.api.review_helpers import access_rows, decide, note_detail, review_settings
from tests.api.round_helpers import (
    GREEN,
    ORANGE,
    ROUNDS,
    approve_together,
    check,
    draw,
    green_notes,
    group_view,
    orange_notes,
)
from tests.builders import practice_with_provider

DROPPED = UnverifiedQuote(element="data", item="Hemoglobin", field="quote", quote="Hemoglobin 9.1")


def dropped_quote_report():
    report = matching_report()
    return report.model_copy(update={"em": report.em.model_copy(update={"unverified": [DROPPED]})})


async def test_a_round_samples_at_least_five_and_one_click_approves_the_rest(harness, icd_catalog):
    practice, ids = await green_notes(harness, icd_catalog, 7)
    view = await group_view(harness, practice)
    assert (view["waiting"], view["percent"], view["round"], view["ended"]) == (7, 5, None, False)

    drawn = (await harness.client.post(ROUNDS, headers=practice.admin, json=GREEN)).json()
    round_ = drawn["round"]
    assert (round_["status"], round_["notes"], round_["next_page"], drawn["waiting"]) == ("checking", 7, 7, 0)
    assert 5 <= len(round_["samples"]) <= 7 and all(sample["assigned_to"] for sample in round_["samples"])
    assert (await harness.client.post(f"{ROUNDS}/{round_['id']}/approve", headers=practice.admin)).status_code == 409
    for sample in round_["samples"]:
        checked = await check(harness, practice, round_["id"], sample["note_id"], result=AGREED)
    assert checked["round"]["status"] == "approvable"

    approved = await harness.client.post(f"{ROUNDS}/{round_['id']}/approve", headers=practice.admin)

    assert approved.json() == {"approved": sorted(ids), "skipped": [], "more": False}
    for note_id in ids:
        assert (await note_detail(harness, practice, note_id))["note"]["status"] == "approved"
    assert (await group_view(harness, practice))["round"] is None


async def test_opening_a_rounds_sample_is_in_the_access_log(harness, icd_catalog):
    practice, _ = await green_notes(harness, icd_catalog, 6)
    await group_view(harness, practice)
    round_ = await draw(harness, practice, GREEN)
    await group_view(harness, practice)

    listed = [row["detail"] for row in await access_rows(harness, practice) if row["action"] == "listed notes"]

    assert [detail for detail in listed if "round" in detail] == [f"level correct round, {len(round_['samples'])} rows"]


async def test_a_note_marked_not_right_stays_out_of_the_round_when_the_sample_still_passes(harness, icd_catalog):
    practice, ids = await green_notes(harness, icd_catalog, 7)
    assert (
        await review_settings(harness, practice, ask_lower_acceptance=False, sample_pass_percent=50)
    ).status_code == 200
    round_ = await draw(harness, practice, GREEN)
    [missed, *rest] = [sample["note_id"] for sample in round_["samples"]]

    await check(harness, practice, round_["id"], missed, result=CHANGED)
    for note_id in rest:
        checked = await check(harness, practice, round_["id"], note_id, result=AGREED)
    approved = (await harness.client.post(f"{ROUNDS}/{round_['id']}/approve", headers=practice.admin)).json()

    assert checked["round"]["status"] == "approvable"
    assert approved["approved"] == sorted(note_id for note_id in ids if note_id != missed)
    assert (await note_detail(harness, practice, missed))["note"]["status"] == "ready"
    assert (await group_view(harness, practice))["waiting"] == 0


async def test_a_sample_is_checked_with_the_result_the_round_stores(harness, icd_catalog):
    practice, _ = await green_notes(harness, icd_catalog, 5)
    assert (await review_settings(harness, practice, sample_pass_percent=50)).status_code == 200
    round_ = await draw(harness, practice, GREEN)
    [first, second, *_] = [sample["note_id"] for sample in round_["samples"]]
    path = f"{ROUNDS}/{round_['id']}/samples/{first}"

    refused = [
        await harness.client.post(path, headers=practice.admin, json=body)
        for body in ({"agreed": True}, {"result": "right"}, {"result": None})
    ]
    await check(harness, practice, round_["id"], first, result=AGREED)
    view = await check(harness, practice, round_["id"], second, result=CHANGED)

    assert [reply.status_code for reply in refused] == [422, 422, 422]
    results = {sample["note_id"]: sample["result"] for sample in view["round"]["samples"]}
    assert (results[first], results[second]) == ("agreed", "changed")
    checked = [row["detail"] for row in await access_rows(harness, practice) if row["action"] == "sample checked"]
    assert sorted(checked) == ["not right", "right"]


async def test_a_sample_below_the_pass_mark_is_widened_once_then_left_for_one_by_one_review(harness, icd_catalog):
    practice, _ = await green_notes(harness, icd_catalog, 7)
    round_ = await draw(harness, practice, GREEN)
    first = [sample["note_id"] for sample in round_["samples"]]

    await check(harness, practice, round_["id"], first[0], result=CHANGED)
    for note_id in first[1:]:
        view = await check(harness, practice, round_["id"], note_id, result=AGREED)
    while view["round"] is not None and any(sample["result"] is None for sample in view["round"]["samples"]):
        pending = next(sample for sample in view["round"]["samples"] if sample["result"] is None)
        view = await check(harness, practice, round_["id"], pending["note_id"], result=AGREED)

    assert (view["round"], view["ended"], view["waiting"]) == (None, True, 0)


async def test_with_sampling_off_there_is_no_round_to_draw(harness, icd_catalog):
    practice, _ = await green_notes(harness, icd_catalog, 1)
    assert (
        await review_settings(harness, practice, ask_lower_acceptance=False, sample_percent_correct=0)
    ).status_code == 200

    refused = await harness.client.post(ROUNDS, headers=practice.admin, json=GREEN)

    assert (refused.status_code, refused.json()["message"]) == (
        409,
        "sampling is off for this group; approve the notes one by one",
    )


async def test_approving_notes_together_skips_round_notes_and_the_notes_of_an_ended_round(harness, icd_catalog):
    practice, ids = await green_notes(harness, icd_catalog, 6)
    round_ = await draw(harness, practice, GREEN)

    during = await approve_together(harness, practice, ids)

    view = await group_view(harness, practice)
    assert during == []
    assert view["round"]["status"] == "checking"
    assert all(sample["result"] is None for sample in view["round"]["samples"])
    [missed, *rest] = [sample["note_id"] for sample in round_["samples"]]
    await check(harness, practice, round_["id"], missed, result=CHANGED)
    for note_id in rest:
        ended = await check(harness, practice, round_["id"], note_id, result=AGREED)
    assert (ended["round"], ended["ended"], ended["waiting"]) == (None, True, 0)
    assert await approve_together(harness, practice, ids) == []


async def test_accepting_bodhas_higher_level_on_a_sampled_note_keeps_it_in_the_round(harness, icd_catalog):
    practice, _ = await orange_notes(harness, icd_catalog, 5)
    round_ = await draw(harness, practice, ORANGE)
    sampled = round_["samples"][0]["note_id"]

    decided = await decide(harness, practice, sampled, {"choices": {"em": "accept"}})

    assert decided.status_code == 200, decided.text
    view = await group_view(harness, practice, "billed_lower")
    assert view["round"]["notes"] == 5
    assert [sample["result"] for sample in view["round"]["samples"] if sample["note_id"] == sampled] == [None]


async def test_a_sampled_note_that_moves_leaves_without_a_result_and_another_note_takes_its_place(harness, icd_catalog):
    practice, _ = await green_notes(harness, icd_catalog, 9)
    round_ = await draw(harness, practice, GREEN)
    moved = round_["samples"][0]["note_id"]

    flagged = await harness.client.post(f"/api/notes/{moved}/flag", headers=practice.admin, json={"reason": "check"})

    assert flagged.status_code == 200, flagged.text
    view = (await group_view(harness, practice))["round"]
    assert view["notes"] == 8
    assert [sample["result"] for sample in view["samples"] if sample["note_id"] == moved] == [None]
    assert len(view["samples"]) == len(round_["samples"]) + 1


async def test_a_note_read_again_leaves_the_round_it_was_drawn_into(harness, icd_catalog):
    practice, _ = await green_notes(harness, icd_catalog, 9)
    round_ = await draw(harness, practice, GREEN)
    async with SessionFactory() as db:
        member = await db.scalar(select(RoundNote).where(RoundNote.sampled.is_(False)).limit(1))
        await db.execute(update(RoundNote).where(RoundNote.id == member.id).values(analysis_id="an-earlier-reading"))
        await db.commit()
    async with SessionFactory() as db:
        await refresh_placement(db, await db.get_one(Note, member.note_id))
        await db.commit()

    view = await group_view(harness, practice)

    assert (view["round"]["id"], view["round"]["notes"], view["waiting"]) == (round_["id"], 8, 1)


async def test_a_note_whose_reading_dropped_a_quote_is_always_in_the_sample(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    for index in range(1, 7):
        await read_note(harness, practice, icd_catalog, index, matching_report())
    doubted = await read_note(harness, practice, icd_catalog, 7, dropped_quote_report())

    round_ = await draw(harness, practice, GREEN)

    assert round_["notes"] == 7
    assert doubted in {sample["note_id"] for sample in round_["samples"]}


async def test_bodha_draws_each_sampled_group_at_seven_in_the_morning_when_enough_notes_wait(harness, icd_catalog):
    practice, _ = await green_notes(harness, icd_catalog, 5)
    async with SessionFactory() as db:
        zone = zone_named(await db.scalar(select(Practice.time_zone).where(Practice.id == practice.id)))
    day = datetime.now(UTC).astimezone(zone).date()
    early = datetime.combine(day, time(6, 55), zone).astimezone(UTC)
    morning = datetime.combine(day, time(7, 5), zone).astimezone(UTC)

    async with SessionFactory() as db:
        assert await draw_daily_rounds(db, early) == 0
        assert await draw_daily_rounds(db, morning) == 1
        assert await draw_daily_rounds(db, morning) == 0
        rounds = list((await db.scalars(select(ReviewRound))).all())
        logged = await db.scalar(select(Activity.detail).where(Activity.action == "review round drawn"))

    assert [(item.level_group, item.drawn_by) for item in rounds] == [("level_correct", None)]
    assert logged.endswith("drawn automatically")
    assert (await group_view(harness, practice))["round"]["notes"] == 5
