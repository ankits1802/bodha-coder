import json
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select, update

from app.ai.errors import ModelRequestRejected
from app.core.config import get_settings
from app.core.db import SessionFactory
from app.models import Batch, Note
from app.worker import process_one
from tests.api.audit_helpers import file_for, project_id, upload_into
from tests.builders import (
    BILLED,
    analysis_deps,
    invite_member,
    practice_with_provider,
    read_next_note,
    sign_in,
)
from tests.fakes import NOTE_TEXT, FailingReviewer, text_pdf

BATCHES = "/api/notes/batches"
CHICAGO = ZoneInfo("America/Chicago")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
REFUSED = "The Gemini account has no credits left (HTTP 402)."
PRIYA = {"name": "Priya Nair", "email": "priya@lakeside.example.com", "role": "coder"}


def _today() -> str:
    now = datetime.now(CHICAGO)
    return f"{now.day} {MONTHS[now.month - 1]}"


def _today_iso() -> str:
    return datetime.now(CHICAGO).date().isoformat()


async def _upload(harness, practice, headers, days: list[str], *, run: str | None = None):
    details = [
        {"billed": "99215", "provider_id": practice.provider_id, "service_date": day, "place_code": "11"}
        for day in days
    ]
    data = {"visit_type": "Established patient", "details": json.dumps(details), **({"upload_run": run} if run else {})}
    files = [
        ("files", (f"visit {index}.pdf", text_pdf(f"{NOTE_TEXT} Visit {index} {day}."), "application/pdf"))
        for index, day in enumerate(days)
    ]
    sent = await harness.client.post("/api/uploads", headers=headers, data=data, files=files)
    assert sent.status_code == 200, sent.text
    return sent.json()


async def _batches(harness, headers, **params):
    found = await harness.client.get(BATCHES, headers=headers, params=params)
    assert found.status_code == 200, found.text
    return found.json()


async def _rows(harness, headers, **params):
    return (await harness.client.get("/api/notes", headers=headers, params=params)).json()


async def test_each_upload_is_one_batch_named_for_its_uploader_and_listed_newest_first(harness):
    practice = await practice_with_provider(harness)
    await invite_member(harness, practice, **PRIYA)
    priya = await sign_in(harness.client, PRIYA["email"])
    first = await _upload(harness, practice, practice.admin, ["2026-11-24", "2026-11-25"])
    second = await _upload(harness, practice, priya, ["2026-11-25"])

    listed = await _batches(harness, practice.admin)

    assert [(item["id"], item["name"], item["uploaded_by_name"]) for item in listed] == [
        (second["run_id"], f"Priya's batch · {_today()}", "Priya Nair"),
        (first["run_id"], f"Practice's batch · {_today()}", "Practice Admin"),
    ]
    assert [(item["total"], item["ready"], item["reading"], item["failed"]) for item in listed] == [
        (1, 0, 1, 0),
        (2, 0, 2, 0),
    ]
    assert [(item["counts"], item["next_note_id"], item["renamable"]) for item in listed] == [
        ({"queued": 1}, None, True),
        ({"queued": 2}, None, True),
    ]
    assert [item["uploaded_on"] for item in listed] == [_today_iso(), _today_iso()]
    assert len(first["batch_ids"]) == 2


async def test_the_list_takes_one_batch_and_its_rows_name_their_batch(harness):
    practice = await practice_with_provider(harness)
    first = await _upload(harness, practice, practice.admin, ["2026-11-24", "2026-11-25"])
    second = await _upload(harness, practice, practice.admin, ["2026-11-25"])

    everything = await _rows(harness, practice.admin)
    one = await _rows(harness, practice.admin, batch=first["run_id"])
    totals = sum(item["total"] for item in await _batches(harness, practice.admin))

    assert (everything["total"], one["total"], totals) == (3, 2, 3)
    assert {row["batch_id"] for row in one["items"]} == {first["run_id"]}
    assert {row["batch_id"] for row in everything["items"]} == {first["run_id"], second["run_id"]}


async def test_the_parts_of_one_upload_run_stay_one_batch(harness):
    practice = await practice_with_provider(harness)
    run = "0f6d2b8e-1c4a-4e7b-9a3d-2b5c8e1f4a70"
    await _upload(harness, practice, practice.admin, ["2026-11-24"], run=run)
    await _upload(harness, practice, practice.admin, ["2026-11-25"], run=run)

    [batch] = await _batches(harness, practice.admin)

    assert (batch["id"], batch["total"]) == (run, 2)
    async with SessionFactory() as db:
        runs = (await db.scalars(select(Batch.upload_run).where(Batch.practice_id == practice.id))).all()
    assert sorted(runs) == [run, run]


async def test_a_lane_counts_only_what_it_shows_and_names_the_next_ready_note(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    sent = await _upload(harness, practice, practice.admin, ["2026-11-25"])
    await read_next_note(harness, icd_catalog)
    [row] = (await _rows(harness, practice.admin, batch=sent["run_id"]))["items"]

    coder = await _batches(harness, practice.admin, lane="coder")
    approve = await _batches(harness, practice.admin, lane="approve")

    assert [(item["id"], item["total"], item["ready"], item["next_note_id"]) for item in coder] == [
        (sent["run_id"], 1, 1, row["id"])
    ]
    assert approve == []
    assert (row["em_action"], row["visit_code"], "99214" in row["suggested"]) == ("lower", "99214", True)


async def test_notes_without_a_run_are_earlier_notes_listed_last_and_never_renamed_or_voided(harness):
    practice = await practice_with_provider(harness)
    old = await _upload(harness, practice, practice.admin, ["2026-11-20"])
    new = await _upload(harness, practice, practice.admin, ["2026-11-25"])
    async with SessionFactory() as db:
        kept = await db.get_one(Batch, old["batch_id"])
        earlier = Batch(
            practice_id=practice.id,
            provider_id=kept.provider_id,
            service_date=kept.service_date,
            place_code=kept.place_code,
            visit_type=kept.visit_type,
            source="intake",
        )
        db.add(earlier)
        await db.flush()
        await db.execute(update(Note).where(Note.batch_id == kept.id).values(batch_id=earlier.id))
        await db.commit()

    listed = await _batches(harness, practice.admin)
    rows = await _rows(harness, practice.admin, batch="earlier")
    renamed = await harness.client.patch("/api/batches/earlier", headers=practice.admin, json={"name": "Old"})
    voided = await harness.client.post(
        "/api/upload-runs/earlier/void", headers=practice.admin, json={"reason": "uploaded_by_mistake"}
    )

    assert [(item["id"], item["name"], item["renamable"], item["counts"]) for item in listed] == [
        (new["run_id"], f"Practice's batch · {_today()} · 2", True, {"queued": 1}),
        ("earlier", "Earlier notes", False, {}),
    ]
    assert (listed[1]["uploaded_by_name"], listed[1]["uploaded_on"]) == (None, None)
    assert [(row["batch_id"], row["service_date"]) for row in rows["items"]] == [(None, "2026-11-20")]
    assert (renamed.status_code, voided.status_code) == (404, 404)


async def test_a_batch_row_whose_run_this_practice_does_not_hold_stays_with_earlier_notes(harness):
    practice = await practice_with_provider(harness)
    sent = await _upload(harness, practice, practice.admin, ["2026-11-20"])
    unkept = "5d1c7a2e-8b3f-4c6d-9e0a-1f2b3c4d5e6f"
    async with SessionFactory() as db:
        kept = await db.get_one(Batch, sent["batch_id"])
        orphan = Batch(
            practice_id=practice.id,
            provider_id=kept.provider_id,
            service_date=kept.service_date,
            place_code=kept.place_code,
            visit_type=kept.visit_type,
            source="intake",
            upload_run=unkept,
        )
        db.add(orphan)
        await db.flush()
        await db.execute(update(Note).where(Note.batch_id == kept.id).values(batch_id=orphan.id))
        await db.commit()

    listed = await _batches(harness, practice.admin)
    earlier = await _rows(harness, practice.admin, batch="earlier")
    by_unkept_run = await _rows(harness, practice.admin, batch=unkept)

    assert [(item["id"], item["total"]) for item in listed] == [("earlier", 1)]
    assert (earlier["total"], [row["batch_id"] for row in earlier["items"]]) == (1, [None])
    assert by_unkept_run["total"] == 0


async def test_a_failed_read_names_its_reason_in_its_row_and_its_batch_counts_it(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    sent = await _upload(harness, practice, practice.admin, ["2026-11-25"])
    deps = analysis_deps(harness, icd_catalog, FailingReviewer(ModelRequestRejected(REFUSED, status=402)))
    assert await process_one(deps, get_settings()) is True

    [row] = (await _rows(harness, practice.admin, batch=sent["run_id"]))["items"]
    [batch] = await _batches(harness, practice.admin)

    assert (row["status"], row["failure"]) == ("failed", "The Gemini account has no credits left (HTTP 402)")
    assert (batch["total"], batch["failed"], batch["counts"]) == (1, 1, {"failed": 1})


async def test_a_project_keeps_its_own_batches_and_the_regular_queue_never_lists_them(harness):
    practice = await practice_with_provider(harness)
    regular = await _upload(harness, practice, practice.admin, ["2026-11-25"])
    project = await project_id(harness, practice)
    audited = await upload_into(harness, practice, project, {file_for(1): BILLED})
    assert audited.status_code == 200, audited.text
    audit_run = audited.json()["run_id"]

    plain = await _batches(harness, practice.admin)
    scoped = await _batches(harness, practice.admin, project_id=project)
    rows = await _rows(harness, practice.admin, project_id=project, batch=audit_run)

    assert [item["id"] for item in plain] == [regular["run_id"]]
    assert [(item["id"], item["total"]) for item in scoped] == [(audit_run, 1)]
    assert [row["batch_id"] for row in rows["items"]] == [audit_run]


async def test_upload_history_and_today_name_the_project_of_an_audit_upload_so_its_link_opens_that_queue(harness):
    practice = await practice_with_provider(harness)
    regular = await _upload(harness, practice, practice.admin, ["2026-11-25"])
    project = await project_id(harness, practice)
    audited = await upload_into(harness, practice, project, {file_for(1): BILLED})
    assert audited.status_code == 200, audited.text

    history = (await harness.client.get("/api/batches", headers=practice.admin)).json()["items"]
    today = (await harness.client.get("/api/today", headers=practice.admin)).json()["batches"]

    expected = {(regular["run_id"], None), (audited.json()["run_id"], project)}
    assert {(row["run_id"], row["project_id"]) for row in history} == expected
    assert {(row["run_id"], row["project_id"]) for row in today} == expected


async def test_upload_history_and_today_name_the_batch_each_row_belongs_to(harness):
    practice = await practice_with_provider(harness)
    sent = await _upload(harness, practice, practice.admin, ["2026-11-24", "2026-11-25"])

    history = (await harness.client.get("/api/batches", headers=practice.admin)).json()["items"]
    today = (await harness.client.get("/api/today", headers=practice.admin)).json()["batches"]

    assert sorted(row["id"] for row in history) == sorted(sent["batch_ids"])
    assert {row["run_id"] for row in history} == {row["run_id"] for row in today} == {sent["run_id"]}


async def test_another_practice_never_sees_or_filters_by_a_batch_it_does_not_hold(harness):
    lakeside = await practice_with_provider(harness)
    hillside = await practice_with_provider(harness, name="Hillside", admin_email="admin@hillside.example.com")
    sent = await _upload(harness, lakeside, lakeside.admin, ["2026-11-25"])

    assert await _batches(harness, hillside.admin) == []
    assert (await _rows(harness, hillside.admin, batch=sent["run_id"]))["total"] == 0


async def test_a_note_names_its_batch_on_its_detail_so_the_back_link_returns_to_it(harness):
    practice = await practice_with_provider(harness)
    sent = await _upload(harness, practice, practice.admin, ["2026-11-24"])
    note_id = (await _rows(harness, practice.admin))["items"][0]["id"]

    detail = await harness.client.get(f"/api/notes/{note_id}", headers=practice.admin)

    assert detail.status_code == 200, detail.text
    assert detail.json()["batch"] == {"id": sent["run_id"], "name": f"Practice's batch · {_today()}"}
