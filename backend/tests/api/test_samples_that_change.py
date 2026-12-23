from sqlalchemy import update

from app.core.db import SessionFactory
from app.models import Note
from app.models.review_rounds import AGREED
from tests.api.quality_helpers import read_note, verified_matching_report
from tests.api.review_helpers import approve, decide
from tests.api.round_helpers import GREEN, ROUNDS, check, check_all, draw, green_notes, group_view
from tests.builders import DOCUMENTED, practice_with_provider

SKIP_DIABETES = {"choices": {"dx:E11.9": "skip"}, "reasons": {"dx:E11.9": DOCUMENTED}}
SAMPLES = 5


async def _notes_with_added_diagnoses(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    report = verified_matching_report()
    ids = [
        await read_note(harness, practice, icd_catalog, index, report, billed="99215")
        for index in range(1, SAMPLES + 1)
    ]
    return practice, ids


async def _counts(harness, practice) -> tuple[int, int]:
    agreement = await harness.client.get("/api/quality/rounds", headers=practice.admin)
    green = agreement.json()["groups"][0]
    return green["right"], green["not_right"]


async def test_a_sample_marked_right_whose_coder_then_departs_from_bodha_counts_as_not_right(harness, icd_catalog):
    practice, ids = await _notes_with_added_diagnoses(harness, icd_catalog)
    round_ = await draw(harness, practice, GREEN)
    assert (await check_all(harness, practice, round_))["round"]["status"] == "approvable"
    assert await _counts(harness, practice) == (SAMPLES, 0)

    departed = await decide(harness, practice, ids[0], SKIP_DIABETES)

    assert departed.status_code == 200, departed.text
    view = await group_view(harness, practice)
    assert (view["round"], view["ended"]) == (None, True)
    assert await _counts(harness, practice) == (SAMPLES - 1, 1)


async def test_an_approved_sample_that_is_reopened_and_changed_counts_as_not_right(harness, icd_catalog):
    practice, ids = await _notes_with_added_diagnoses(harness, icd_catalog)
    round_ = await draw(harness, practice, GREEN)
    assert (await approve(harness, practice, ids[0])).status_code == 200
    for note_id in ids[1:]:
        view = await check(harness, practice, round_["id"], note_id, result=AGREED)
    assert view["round"]["status"] == "approvable"

    reopened = await harness.client.post(f"/api/notes/{ids[0]}/reopen", headers=practice.admin)
    departed = await decide(harness, practice, ids[0], SKIP_DIABETES)

    assert (reopened.status_code, departed.status_code) == (200, 200)
    assert (await group_view(harness, practice))["round"] is None
    assert await _counts(harness, practice) == (SAMPLES - 1, 1)


async def test_a_sample_being_read_again_cannot_be_marked(harness, icd_catalog):
    practice, _ = await green_notes(harness, icd_catalog, SAMPLES)
    round_ = await draw(harness, practice, GREEN)
    note_id = round_["samples"][0]["note_id"]
    async with SessionFactory() as db:
        await db.execute(update(Note).where(Note.id == note_id).values(status="queued"))
        await db.commit()
    path = f"{ROUNDS}/{round_['id']}/samples/{note_id}"

    refused = [
        await harness.client.post(path, headers=practice.admin, json={"result": result})
        for result in ("agreed", "changed")
    ]

    assert [reply.status_code for reply in refused] == [409, 409]
    view = await group_view(harness, practice)
    assert {sample["result"] for sample in view["round"]["samples"]} == {None}
