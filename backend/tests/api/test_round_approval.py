import json

from sqlalchemy import select, update

from app.core.db import SessionFactory
from app.models import Note, SigningEvent, Suggestion
from app.services import round_approval
from app.services.approval import ROUND_STATEMENT, SHARED_ROUND_STATEMENT
from app.services.finding import VISIT_KIND
from tests.api.quality_helpers import matching_report, read_as
from tests.api.review_helpers import decide, text_only_provider, texts_off
from tests.api.round_helpers import (
    GREEN,
    ORANGE,
    ROUNDS,
    approve_round,
    check_all,
    draw,
    green_notes,
    group_view,
    level_requests,
    orange_notes,
)
from tests.builders import SERVICE_DAY, invite_member, patient_named, read_next_note, sign_in, upload_note
from tests.fakes import NOTE_TEXT

CODER = "cora@lakeside.example.com"
PROVIDER_EMAIL = "varga@clinic.example.com"


async def _statements() -> set[str]:
    async with SessionFactory() as db:
        events = (await db.scalars(select(SigningEvent))).all()
    return {json.loads(event.envelope)["statement"] for event in events}


async def test_notes_a_round_cannot_approve_leave_it_at_once_so_the_round_finishes(harness, icd_catalog, monkeypatch):
    monkeypatch.setattr(round_approval, "ROUND_PAGE", 2)
    practice, ids = await orange_notes(harness, icd_catalog, 5, ask_raise_approval=True)
    round_ = await draw(harness, practice, ORANGE)
    assert (await check_all(harness, practice, round_))["round"]["status"] == "approvable"
    texts_off(monkeypatch)
    await text_only_provider(practice.provider_id)

    clicks = [await approve_round(harness, practice, round_["id"]) for _ in range(3)]

    ordered = sorted(ids)
    assert [click["skipped"] for click in clicks] == [ordered[:2], ordered[2:4], ordered[4:]]
    assert [(click["approved"], click["more"]) for click in clicks] == [([], True), ([], True), ([], False)]
    view = await group_view(harness, practice, "billed_lower")
    assert (view["round"], view["waiting"]) == (None, 0)
    assert await level_requests() == []
    refused = await harness.client.post(ROUNDS, headers=practice.admin, json=ORANGE)
    assert refused.status_code == 409


async def test_approving_a_billed_lower_round_asks_each_provider_in_one_message(harness, icd_catalog):
    practice, ids = await orange_notes(harness, icd_catalog, 5, ask_raise_approval=True)
    round_ = await draw(harness, practice, ORANGE)
    await check_all(harness, practice, round_)
    sent_before = len(harness.messenger.sent)

    approved = await approve_round(harness, practice, round_["id"])

    assert approved == {"approved": sorted(ids), "skipped": [], "more": False}
    requests = await level_requests()
    assert [(item.status, item.questions[0]["direction"]) for item in requests] == [("sent", "raise")] * 5
    assert [to for to, _ in harness.messenger.sent[sent_before:] if to == PROVIDER_EMAIL] == [PROVIDER_EMAIL]


async def test_the_round_statement_says_the_approver_checked_the_sample_only_when_they_did(harness, icd_catalog):
    practice, _ = await green_notes(harness, icd_catalog, 5)
    await invite_member(harness, practice, name="Cora Coder", email=CODER, role="coder")
    coder = await sign_in(harness.client, CODER, secret_box=practice.secrets)
    round_ = await draw(harness, practice, GREEN)
    for sample in round_["samples"]:
        path = f"{ROUNDS}/{round_['id']}/samples/{sample['note_id']}"
        checked = await harness.client.post(path, headers=coder, json={"result": "agreed"})
        assert checked.status_code == 200, checked.text

    await approve_round(harness, practice, round_["id"])

    assert await _statements() == {SHARED_ROUND_STATEMENT}
    assert ROUND_STATEMENT != SHARED_ROUND_STATEMENT


async def test_a_round_never_approves_a_note_whose_visit_code_was_read_from_its_text(harness, icd_catalog):
    practice, ids = await green_notes(harness, icd_catalog, 5)
    patient = patient_named(6)
    uploaded = await upload_note(
        harness,
        practice,
        file_name=f"{SERVICE_DAY} - {patient} - 99215 - Visit 6.pdf",
        body=f"{NOTE_TEXT} Visit 6. CPT coded: 99215",
        billed="",
    )
    assert uploaded.status_code == 200, uploaded.text
    await read_next_note(harness, icd_catalog, read_as(matching_report(), patient))
    listing = await harness.client.get(f"/api/notes?batch={uploaded.json()['run_id']}", headers=practice.admin)
    filled = listing.json()["items"][0]["id"]
    async with SessionFactory() as db:
        assert (await db.get_one(Note, filled)).sampleable is False
        await db.execute(update(Note).where(Note.id == filled).values(sampleable=True))
        await db.commit()
    round_ = await draw(harness, practice, GREEN)
    await check_all(harness, practice, round_)

    approved = await approve_round(harness, practice, round_["id"])

    assert approved["approved"] == sorted(ids)
    async with SessionFactory() as db:
        assert (await db.get_one(Note, filled)).status == "ready"


async def test_a_round_approved_at_the_higher_level_leaves_out_a_note_whose_coder_kept_the_billed_one(
    harness, icd_catalog
):
    practice, ids = await orange_notes(harness, icd_catalog, 5, ask_raise_approval=True)
    round_ = await draw(harness, practice, ORANGE)
    kept = ids[2]
    assert (await decide(harness, practice, kept, {"choices": {"em": "keep"}})).status_code == 200
    await check_all(harness, practice, round_)

    outcome = await approve_round(harness, practice, round_["id"])

    assert outcome == {"approved": sorted(set(ids) - {kept}), "skipped": [kept], "more": False}
    assert len(await level_requests()) == 4
    async with SessionFactory() as db:
        assert (await db.get_one(Note, kept)).status == "ready"


async def test_a_round_leaves_a_better_paid_family_without_a_reason_to_the_coder(harness, icd_catalog):
    practice, ids = await orange_notes(harness, icd_catalog, 5, ask_raise_approval=True)
    async with SessionFactory() as db:
        note = await db.get_one(Note, ids[2])
        visit = await db.scalar(
            select(Suggestion).where(Suggestion.analysis_id == note.current_analysis_id, Suggestion.kind == VISIT_KIND)
        )
        visit.action, visit.detail = "replace", {**visit.detail, "pays_more": True}
        await db.commit()
    round_ = await draw(harness, practice, ORANGE)
    await check_all(harness, practice, round_)

    outcome = await approve_round(harness, practice, round_["id"])

    assert outcome == {"approved": sorted(set(ids) - {ids[2]}), "skipped": [ids[2]], "more": False}


async def test_a_round_that_bills_as_billed_approves_a_note_whose_coder_kept_the_billed_level(harness, icd_catalog):
    practice, ids = await orange_notes(harness, icd_catalog, 5)
    round_ = await draw(harness, practice, ORANGE)
    assert (await decide(harness, practice, ids[2], {"choices": {"em": "keep"}})).status_code == 200
    await check_all(harness, practice, round_)

    assert (await approve_round(harness, practice, round_["id"]))["approved"] == sorted(ids)
