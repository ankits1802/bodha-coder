from sqlalchemy import select, update

from app.ai.contracts import PatientFacts, ReviewReport
from app.core.db import SessionFactory
from app.models import Note
from app.services.approval import SAME_VISIT_REFUSAL
from tests.api.quality_helpers import approved_note, matching_report, read_note
from tests.api.review_helpers import access_rows, approve, note_detail
from tests.api.round_helpers import GREEN, approve_round, approve_together, check_all, draw, green_notes
from tests.builders import (
    Harness,
    Practice,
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

SAME_DAY = "Seen twice that day: morning visit and an evening visit"
SAME_VISIT = ("coder", "same_visit", "Same visit as another note")


def as_patient(report: ReviewReport, name: str) -> ReviewReport:
    return report.model_copy(update={"patient": PatientFacts(name=name, age=67, sex="female")})


async def rescan(harness: Harness, icd_catalog, practice: Practice, patient: str, name: str = "scan-0042.pdf") -> str:
    sent = await upload_note(harness, practice, file_name=name, body=f"{NOTE_TEXT} Scanned again as {name}.")
    assert (sent.status_code, sent.json()["accepted"]) == (200, [name])
    await read_next_note(harness, icd_catalog, as_patient(matching_report(), patient))
    listing = await harness.client.get(f"/api/notes?batch_id={sent.json()['batch_id']}", headers=practice.admin)
    return listing.json()["items"][0]["id"]


async def one_visit_twice(harness: Harness, icd_catalog) -> tuple[Practice, str, str]:
    practice = await practice_with_provider(harness)
    first = await read_note(harness, practice, icd_catalog, 1, matching_report())
    second = await rescan(harness, icd_catalog, practice, "Marisol Reyes")
    return practice, first, second


async def placement(note_id: str) -> tuple[str | None, str | None, str | None]:
    async with SessionFactory() as db:
        note = await db.get_one(Note, note_id)
        return note.lane, note.lane_reason, note.headline


async def separate(harness: Harness, practice: Practice, note_id: str, other: str, reason: str = SAME_DAY):
    path = f"/api/notes/{note_id}/separate-visits"
    return await harness.client.post(path, headers=practice.admin, json={"other_note_id": other, "reason": reason})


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
    stranger = await rescan(harness, icd_catalog, practice, "Jonah Pike", "scan-0043.pdf")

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
    practice, ids = await green_notes(harness, icd_catalog, 5)
    round_ = await draw(harness, practice, GREEN)
    await check_all(harness, practice, round_)
    sampled = {sample["note_id"] for sample in round_["samples"]}
    target = next(note_id for note_id in ids if note_id not in sampled)

    await rescan(harness, icd_catalog, practice, patient_named(ids.index(target) + 1))
    outcome = await approve_round(harness, practice, round_["id"])

    assert target not in outcome["approved"]
    assert sorted(outcome["approved"]) == sorted(note_id for note_id in ids if note_id != target)
    assert await placement(target) == SAME_VISIT
