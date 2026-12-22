from sqlalchemy import select, update

from app.core.db import SessionFactory
from app.models import Note
from app.services import placement as placement_service
from app.services import same_visits
from app.services.approval import SAME_VISIT_REFUSAL
from tests.api.quality_helpers import approved_note, matching_report, read_as
from tests.api.review_helpers import access_rows, approve, note_detail
from tests.api.round_helpers import GREEN, approve_round, approve_together, check_all, draw, green_notes
from tests.api.same_visit_helpers import SAME_DAY, SAME_VISIT, one_visit_twice, placement, rescan, separate
from tests.builders import (
    adopt_signature,
    invite_member,
    patient_named,
    practice_with_provider,
    read_next_note,
    reviewed_note,
    sign_in,
    upload_note,
)
from tests.fakes import NOTE_TEXT


def counted_visit_reads(monkeypatch) -> list[int]:
    looked: list[int] = []
    real = same_visits.open_same_visits_of

    async def counted(db, notes):
        looked.append(len(notes))
        return await real(db, notes)

    monkeypatch.setattr(same_visits, "open_same_visits_of", counted)
    return looked


async def read_with_stored_name(harness, icd_catalog, stored: str, readings: list[str | None]) -> list[str]:
    practice = await practice_with_provider(harness)
    for index in range(len(readings)):
        sent = await upload_note(harness, practice, file_name=f"visit-{index}.pdf", body=f"{NOTE_TEXT} {index}")
        assert sent.status_code == 200, sent.text
    async with SessionFactory() as db:
        await db.execute(update(Note).where(Note.practice_id == practice.id).values(patient_name=stored))
        await db.commit()
    for reading in readings:
        await read_next_note(harness, icd_catalog, read_as(matching_report(), reading))
    async with SessionFactory() as db:
        return list((await db.scalars(select(Note.id).where(Note.practice_id == practice.id))).all())


async def test_two_read_notes_of_one_visit_wait_for_a_decision_and_neither_is_approved(harness, icd_catalog):
    practice, first, second = await one_visit_twice(harness, icd_catalog)

    assert [await placement(note_id) for note_id in (first, second)] == [SAME_VISIT, SAME_VISIT]
    named = (await note_detail(harness, practice, first))["same_visits"]
    assert [(row["note_id"], row["file_name"], row["status"]) for row in named] == [(second, "scan-0042.pdf", "ready")]
    assert [row["note_id"] for row in (await note_detail(harness, practice, second))["same_visits"]] == [first]
    for note_id in (first, second):
        refused = await approve(harness, practice, note_id)
        assert (refused.status_code, refused.json()["message"]) == (409, SAME_VISIT_REFUSAL)


async def test_bulk_approval_skips_a_same_visit_even_when_its_lane_was_left_behind(harness, icd_catalog):
    practice, first, second = await one_visit_twice(harness, icd_catalog)
    async with SessionFactory() as db:
        stale = {"lane": "approve", "lane_reason": "matches", "headline": "Matches the note"}
        await db.execute(update(Note).where(Note.id.in_([first, second])).values(**stale))
        await db.commit()

    assert await approve_together(harness, practice, [first, second]) == []
    async with SessionFactory() as db:
        statuses = set((await db.scalars(select(Note.status).where(Note.id.in_([first, second])))).all())
    assert statuses == {"ready"}


async def test_separate_visits_confirmed_on_one_note_clear_both_and_are_kept_with_who_and_why(harness, icd_catalog):
    practice, first, second = await one_visit_twice(harness, icd_catalog)

    confirmed = await separate(harness, practice, second, first)

    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["same_visits"] == []
    assert (await note_detail(harness, practice, first))["same_visits"] == []
    assert [(await placement(note_id))[:2] for note_id in (first, second)] == [("approve", "matches")] * 2
    for note_id, other in ((first, second), (second, first)):
        changes = (await note_detail(harness, practice, note_id))["history"]["changes"]
        kept = [(row["field"], row["new"], row["reason"], row["by"]) for row in changes]
        assert kept == [("separate_visit", other, SAME_DAY, "Practice Admin")]
    logged = [(row["action"], row["detail"]) for row in await access_rows(harness, practice)]
    assert ("confirmed separate visits", f"with note {first}") in logged
    assert [(await approve(harness, practice, note_id)).status_code for note_id in (first, second)] == [200, 200]
    assert (await separate(harness, practice, first, second)).status_code == 409


async def test_separate_visits_need_a_reason_and_two_notes_of_one_visit(harness, icd_catalog):
    practice, first, second = await one_visit_twice(harness, icd_catalog)
    stranger = await rescan(harness, icd_catalog, practice, "Jonah Pike", name="scan-0043.pdf")

    assert (await separate(harness, practice, first, second, reason=" ")).status_code == 422
    assert (await separate(harness, practice, first, stranger)).status_code == 409
    assert (await separate(harness, practice, first, first)).status_code == 409
    assert (await separate(harness, practice, first, "0" * 36)).status_code == 404
    assert (await placement(first))[1] == "same_visit"


async def test_voiding_one_note_of_the_visit_frees_the_other(harness, icd_catalog):
    practice, first, second = await one_visit_twice(harness, icd_catalog)

    voided = await harness.client.post(
        "/api/notes/void", headers=practice.admin, json={"note_ids": [second], "reason": "Rescan of the same visit"}
    )

    assert voided.status_code == 200, voided.text
    assert (await placement(first))[:2] == ("approve", "matches")
    assert (await approve(harness, practice, first)).status_code == 200


async def test_a_rescan_read_after_its_visit_was_approved_waits_and_names_the_approved_note(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    first = await approved_note(harness, practice, icd_catalog, 1)

    second = await rescan(harness, icd_catalog, practice, "Marisol Reyes")

    assert await placement(second) == SAME_VISIT
    named = (await note_detail(harness, practice, second))["same_visits"]
    assert [(row["note_id"], row["status"]) for row in named] == [(first, "approved")]
    assert (await approve(harness, practice, second)).status_code == 409


async def test_compliance_cannot_confirm_a_held_note_while_its_visit_is_open(harness, icd_catalog):
    practice, held = await reviewed_note(harness, icd_catalog)
    flagged = await harness.client.post(f"/api/notes/{held}/flag", headers=practice.admin, json={"reason": "Check"})
    assert flagged.status_code == 200, flagged.text
    await rescan(harness, icd_catalog, practice, "Marisol Reyes")
    await invite_member(harness, practice, name="Jordan Diaz", email="jordan@lakeside.example.com", role="compliance")
    compliance = await sign_in(harness.client, "jordan@lakeside.example.com", secret_box=practice.secrets)
    await adopt_signature(harness.client, compliance, name="Jordan Diaz")

    kept = await harness.client.post(
        f"/api/notes/{held}/compliance", headers=compliance, json={"decision": "keep", "reason": "Level supported"}
    )

    assert (kept.status_code, kept.json()["message"]) == (409, SAME_VISIT_REFUSAL)
    assert (await placement(held))[0] == "compliance"


async def test_a_same_visit_found_after_the_round_was_drawn_is_left_out_of_the_round_approval(harness, icd_catalog):
    practice, ids = await green_notes(harness, icd_catalog, 9)
    round_ = await draw(harness, practice, GREEN)
    await check_all(harness, practice, round_)
    sampled = {sample["note_id"] for sample in round_["samples"]}
    target = next(note_id for note_id in ids if note_id not in sampled)

    await rescan(harness, icd_catalog, practice, patient_named(ids.index(target) + 1))
    outcome = await approve_round(harness, practice, round_["id"])

    assert target not in outcome["approved"]
    assert sorted(outcome["approved"]) == sorted(note_id for note_id in ids if note_id != target)
    assert await placement(target) == SAME_VISIT


async def test_bulk_approval_passes_over_a_note_that_left_the_lane_and_reads_the_visits_once(
    harness, icd_catalog, monkeypatch
):
    practice, ids = await green_notes(harness, icd_catalog, 3)
    moved = ids[1]
    flagged = await harness.client.post(f"/api/notes/{moved}/flag", headers=practice.admin, json={"reason": "Check"})
    assert flagged.status_code == 200, flagged.text
    looked = counted_visit_reads(monkeypatch)

    approved = await approve_together(harness, practice, ids)

    assert approved == [ids[0], ids[2]]
    assert looked == [3]
    assert (await placement(moved))[0] == "compliance"


async def test_voiding_locks_the_rounds_of_the_note_and_its_partner_in_one_ordered_call(
    harness, icd_catalog, monkeypatch
):
    practice, first, second = await one_visit_twice(harness, icd_catalog)
    locked: list[list[str]] = []
    real = placement_service.lock_open_rounds

    async def recorded(db, note_ids):
        locked.append(list(note_ids))
        await real(db, note_ids)

    monkeypatch.setattr(placement_service, "lock_open_rounds", recorded)

    voided = await harness.client.post(
        "/api/notes/void", headers=practice.admin, json={"note_ids": [second], "reason": "Rescan of the same visit"}
    )

    assert voided.status_code == 200, voided.text
    assert locked == [sorted([first, second])]
    assert (await placement(first))[:2] == ("approve", "matches")


async def test_a_name_in_the_file_name_holds_nothing_when_the_readings_name_different_patients(harness, icd_catalog):
    ids = await read_with_stored_name(harness, icd_catalog, "Office Visit", ["Jonah Pike", "Oda Vale"])

    assert [(await placement(note_id))[:2] for note_id in ids] == [("approve", "matches")] * 2


async def test_a_reading_that_names_no_patient_holds_nothing(harness, icd_catalog):
    ids = await read_with_stored_name(harness, icd_catalog, "Reyes Marisol", [None, None])

    assert [(await placement(note_id))[:2] for note_id in ids] == [("approve", "matches")] * 2


async def test_an_approved_note_restored_beside_a_note_of_the_same_visit_waits_for_a_decision(harness, icd_catalog):
    practice, first, second = await one_visit_twice(harness, icd_catalog)

    async def change(path: str, body: dict) -> None:
        changed = await harness.client.post(f"/api/notes{path}", headers=practice.admin, json=body)
        assert changed.status_code == 200, changed.text

    await change("/void", {"note_ids": [second], "reason": "scanned twice"})
    assert (await approve(harness, practice, first)).status_code == 200
    await change("/void", {"note_ids": [first], "reason": "wrong copy"})
    await change(f"/{second}/restore", {"reason": "the better copy"})
    assert (await approve(harness, practice, second)).status_code == 200
    await change(f"/{first}/restore", {"reason": "voided by mistake"})

    restored = await note_detail(harness, practice, first)
    assert restored["note"]["status"] == "ready"
    assert await placement(first) == SAME_VISIT
    assert (await note_detail(harness, practice, second))["note"]["status"] == "approved"
