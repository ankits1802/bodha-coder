import json
from datetime import date

from sqlalchemy import select

from app.core.db import SessionFactory
from app.models import Activity, Batch, Note
from app.models.review_rounds import RoundNote
from app.services.analysis import claim_next
from tests.api.inbox_helpers import ask_provider
from tests.api.review_helpers import approve, keep_i10_with_reason
from tests.api.round_helpers import GREEN, draw, green_notes
from tests.batches import NoteFile, upload_batch
from tests.builders import (
    BILLED,
    invite_member,
    patient_named,
    practice_with_provider,
    read_next_note,
    report_for,
    sign_in,
)
from tests.fakes import NOTE_TEXT, text_pdf

SEEN = date(2026, 11, 25)
LATER = date(2026, 11, 26)
MISTAKE = "uploaded_by_mistake"
CODER = {"name": "Priya Nair", "email": "priya@lakeside.example.com", "role": "coder"}


def _sorted(answer):
    return {**answer, "voided": sorted(answer["voided"]), "already_voided": sorted(answer["already_voided"])}


async def _void_batch(harness, headers, batch_id, reason=MISTAKE):
    return await harness.client.post(f"/api/batches/{batch_id}/void", headers=headers, json={"reason": reason})


async def _preview(harness, headers, batch_id):
    return await harness.client.get(f"/api/batches/{batch_id}/void-preview", headers=headers)


async def _batch_of(harness, practice, count):
    files = [NoteFile(f"visit {index}.pdf", text_pdf(f"{NOTE_TEXT} Visit {index}."), BILLED) for index in range(count)]
    await upload_batch(harness, practice, practice.provider_id, SEEN, files)
    history = (await harness.client.get("/api/batches", headers=practice.admin)).json()["items"]
    return history[0]["id"]


async def _statuses(batch_id):
    async with SessionFactory() as db:
        rows = await db.execute(select(Note.id, Note.status).where(Note.batch_id == batch_id).order_by(Note.id))
    return dict(rows.tuples().all())


async def _batch_activity():
    async with SessionFactory() as db:
        rows = await db.execute(select(Activity.actor_name, Activity.detail).where(Activity.action == "batch voided"))
    return list(rows.tuples().all())


async def _voided_entries(harness, practice):
    log = (await harness.client.get("/api/access-log", headers=practice.admin)).json()["items"]
    return sorted((row["note_id"], row["detail"]) for row in log if row["action"] == "voided note")


async def test_an_admin_voids_a_batch_and_a_second_call_changes_nothing(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    batch_id = await _batch_of(harness, practice, 2)
    notes = sorted(await _statuses(batch_id))

    voided = await _void_batch(harness, practice.admin, batch_id)

    assert voided.status_code == 200, voided.text
    assert _sorted(voided.json()) == {"batch_id": batch_id, "voided": notes, "already_voided": [], "refused": []}
    assert (await harness.client.get("/api/batches", headers=practice.admin)).json()["total"] == 0
    detail = (await harness.client.get(f"/api/notes/{notes[0]}", headers=practice.admin)).json()
    assert detail["note"]["voided"]["reason"] == "Uploaded by mistake"
    assert [(row["old"], row["new"], row["reason"]) for row in detail["history"]["changes"]] == [
        ("queued", "voided", "Uploaded by mistake")
    ]
    assert await _voided_entries(harness, practice) == [(notes[0], "was queued"), (notes[1], "was queued")]
    assert await _batch_activity() == [
        ("Practice Admin", f"batch {batch_id}: 2 voided, 0 refused (Uploaded by mistake)")
    ]

    again = await _void_batch(harness, practice.admin, batch_id, reason="uploaded_twice")

    assert _sorted(again.json()) == {"batch_id": batch_id, "voided": [], "already_voided": notes, "refused": []}
    assert len(await _batch_activity()) == 1
    assert len(await _voided_entries(harness, practice)) == 2
    again_detail = (await harness.client.get(f"/api/notes/{notes[0]}", headers=practice.admin)).json()
    assert again_detail["note"]["voided"]["reason"] == "Uploaded by mistake"


async def test_notes_being_read_or_waiting_on_the_provider_are_refused_and_the_rest_voided(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    batch_id = await _batch_of(harness, practice, 3)
    await read_next_note(harness, icd_catalog)
    asked = next(note_id for note_id, status in (await _statuses(batch_id)).items() if status == "ready")
    await ask_provider(harness, practice.admin, asked)
    async with SessionFactory() as db:
        assert await claim_next(db) is not None
    before = await _statuses(batch_id)
    reading = next(note_id for note_id, status in before.items() if status == "reading")
    queued = next(note_id for note_id, status in before.items() if status == "queued")

    voided = await _void_batch(harness, practice.admin, batch_id, reason="wrong_provider_or_date")

    assert voided.status_code == 200, voided.text
    body = voided.json()
    assert (body["voided"], body["already_voided"]) == ([queued], [])
    assert sorted((row["note_id"], row["reason"]) for row in body["refused"]) == sorted(
        [(asked, "provider_request"), (reading, "reading")]
    )
    assert await _statuses(batch_id) == {**before, queued: "voided"}
    history = (await harness.client.get("/api/batches", headers=practice.admin)).json()["items"]
    assert [(row["id"], sum(row["counts"].values())) for row in history] == [(batch_id, 2)]
    assert await _batch_activity() == [
        ("Practice Admin", f"batch {batch_id}: 1 voided, 2 refused (Wrong provider or date)")
    ]


async def test_the_preview_counts_the_notes_the_void_then_takes_and_why_the_others_stay(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    batch_id = await _batch_of(harness, practice, 3)
    await read_next_note(harness, icd_catalog)
    asked = next(note_id for note_id, status in (await _statuses(batch_id)).items() if status == "ready")
    await ask_provider(harness, practice.admin, asked)
    async with SessionFactory() as db:
        assert await claim_next(db) is not None

    preview = await _preview(harness, practice.admin, batch_id)
    voided = await _void_batch(harness, practice.admin, batch_id)

    assert preview.status_code == 200, preview.text
    assert preview.json() == {"voidable": 1, "approved": 0, "kept": {"provider_request": 1, "reading": 1}}
    assert len(voided.json()["voided"]) == 1


async def test_the_preview_counts_approved_notes_among_those_voided_and_exported_ones_as_kept(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    batch_id = await _batch_of(harness, practice, 2)
    for index in (1, 2):
        await read_next_note(harness, icd_catalog, report_for(patient_named(index)))
    first, _ = sorted(await _statuses(batch_id))
    await keep_i10_with_reason(harness, practice, first)
    assert (await approve(harness, practice, first)).status_code == 200

    approved = await _preview(harness, practice.admin, batch_id)
    assert (await harness.client.post("/api/billing/export", headers=practice.admin, json={})).status_code == 200
    exported = await _preview(harness, practice.admin, batch_id)

    assert approved.json() == {"voidable": 2, "approved": 1, "kept": {}}
    assert exported.json() == {"voidable": 1, "approved": 0, "kept": {"exported": 1}}


async def test_only_an_admin_of_the_practice_previews_a_void(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    other = await practice_with_provider(harness, name="Hillside", admin_email="admin@hillside.example.com")
    await invite_member(harness, practice, **CODER)
    coder = await sign_in(harness.client, CODER["email"])
    batch_id = await _batch_of(harness, practice, 1)

    assert (await _preview(harness, coder, batch_id)).status_code == 403
    assert (await _preview(harness, other.admin, batch_id)).status_code == 404
    assert (await _preview(harness, practice.admin, batch_id)).json() == {"voidable": 1, "approved": 0, "kept": {}}


async def test_a_run_given_the_id_of_a_batch_row_never_changes_which_notes_either_void_takes(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    row_id = await _batch_of(harness, practice, 1)
    details = json.dumps([{"billed": BILLED}])
    clash = {"provider_id": practice.provider_id, "service_date": LATER.isoformat(), "place_code": "11"}
    data = {**clash, "visit_type": "Established patient", "details": details, "upload_run": row_id}
    files = [("files", ("clash.pdf", text_pdf(f"{NOTE_TEXT} Clash."), "application/pdf"))]
    sent = await harness.client.post("/api/uploads", headers=practice.admin, data=data, files=files)
    assert (sent.status_code, sent.json()["run_id"]) == (200, row_id), sent.text
    async with SessionFactory() as db:
        [run_row] = (await db.scalars(select(Batch.id).where(Batch.upload_run == row_id))).all()
    [row_note] = await _statuses(row_id)
    [run_note] = await _statuses(run_row)

    by_row = await _void_batch(harness, practice.admin, row_id)
    after_row = {**await _statuses(row_id), **await _statuses(run_row)}
    by_run = await harness.client.post(
        f"/api/upload-runs/{row_id}/void", headers=practice.admin, json={"reason": MISTAKE}
    )

    assert (by_row.json()["voided"], after_row) == ([row_note], {row_note: "voided", run_note: "queued"})
    assert by_run.json()["voided"] == [run_note]
    assert await _statuses(run_row) == {run_note: "voided"}


async def test_an_exported_note_is_refused_as_already_exported_and_the_rest_voided(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    batch_id = await _batch_of(harness, practice, 2)
    for index in (1, 2):
        await read_next_note(harness, icd_catalog, report_for(patient_named(index)))
    exported, ready = sorted(await _statuses(batch_id))
    await keep_i10_with_reason(harness, practice, exported)
    assert (await approve(harness, practice, exported)).status_code == 200
    assert (await harness.client.post("/api/billing/export", headers=practice.admin, json={})).status_code == 200
    assert await _statuses(batch_id) == {exported: "exported", ready: "ready"}

    voided = await _void_batch(harness, practice.admin, batch_id)

    assert voided.status_code == 200, voided.text
    assert voided.json() == {
        "batch_id": batch_id,
        "voided": [ready],
        "already_voided": [],
        "refused": [{"note_id": exported, "reason": "exported"}],
    }
    assert await _statuses(batch_id) == {exported: "exported", ready: "voided"}
    assert await _batch_activity() == [
        ("Practice Admin", f"batch {batch_id}: 1 voided, 1 refused (Uploaded by mistake)")
    ]


async def test_voiding_the_batch_of_a_sampled_note_releases_it_from_its_round(harness, icd_catalog):
    practice, _ = await green_notes(harness, icd_catalog, 3)
    round_ = await draw(harness, practice, GREEN)
    sampled = round_["samples"][0]["note_id"]
    async with SessionFactory() as db:
        batch_id = await db.scalar(select(Note.batch_id).where(Note.id == sampled))

    voided = await _void_batch(harness, practice.admin, batch_id)

    assert voided.json()["voided"] == [sampled]
    async with SessionFactory() as db:
        member = await db.scalar(select(RoundNote).where(RoundNote.note_id == sampled))
    assert member is not None and member.released_at is not None


async def test_only_an_admin_voids_a_batch(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    await invite_member(harness, practice, **CODER)
    coder = await sign_in(harness.client, CODER["email"])
    batch_id = await _batch_of(harness, practice, 1)

    assert (await _void_batch(harness, coder, batch_id)).status_code == 403
    assert set((await _statuses(batch_id)).values()) == {"queued"}
    assert await _batch_activity() == []


async def test_another_practices_batch_is_not_found(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    other = await practice_with_provider(harness, name="Hillside", admin_email="admin@hillside.example.com")
    batch_id = await _batch_of(harness, practice, 1)

    assert (await _void_batch(harness, other.admin, batch_id)).status_code == 404
    assert (await _void_batch(harness, practice.admin, "no-such-batch")).status_code == 404
    assert set((await _statuses(batch_id)).values()) == {"queued"}


async def test_a_reason_outside_the_list_is_refused(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    batch_id = await _batch_of(harness, practice, 1)

    assert (await _void_batch(harness, practice.admin, batch_id, reason="because")).status_code == 422
    assert set((await _statuses(batch_id)).values()) == {"queued"}
