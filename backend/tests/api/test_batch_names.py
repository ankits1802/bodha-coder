import json
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.core.db import SessionFactory
from app.models import Activity, Note
from app.models import Practice as PracticeRow
from app.services.uploads import FHIR_SOURCE, UploadFile, UploadPlan, create_intake_upload, stage_intake_upload
from tests.builders import invite_member, practice_with_provider, sign_in
from tests.fakes import NOTE_TEXT, text_pdf

SEEN = date(2026, 11, 25)
CHICAGO = ZoneInfo("America/Chicago")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
CASEY = {"name": "Casey Lin", "email": "casey@lakeside.example.com", "role": "cdi"}
DANA = {"name": "Dana Ruiz", "email": "dana@lakeside.example.com", "role": "cdi"}
CORA = {"name": "Cora Coder", "email": "cora@lakeside.example.com", "role": "coder"}
CONTROL_REFUSED = "a batch name cannot hold tabs, line breaks or other control characters"
NAME_NEEDED = "give the batch a name"


def _today() -> str:
    now = datetime.now(CHICAGO)
    return f"{now.day} {MONTHS[now.month - 1]}"


async def _upload(harness, practice, headers, days: list[str]) -> dict:
    details = [
        {"billed": "99215", "provider_id": practice.provider_id, "service_date": day, "place_code": "11"}
        for day in days
    ]
    files = [
        ("files", (f"visit {index}.pdf", text_pdf(f"{NOTE_TEXT} Visit {index} {day}."), "application/pdf"))
        for index, day in enumerate(days)
    ]
    data = {"visit_type": "Established patient", "details": json.dumps(details)}
    sent = await harness.client.post("/api/uploads", headers=headers, data=data, files=files)
    assert sent.status_code == 200, sent.text
    return sent.json()


async def _rename(harness, headers, batch_id: str, name: str):
    return await harness.client.patch(f"/api/batches/{batch_id}", headers=headers, json={"name": name})


async def _people(harness, practice, *people) -> list[dict[str, str]]:
    signed = []
    for person in people:
        await invite_member(harness, practice, **person)
        signed.append(await sign_in(harness.client, person["email"]))
    return signed


async def test_the_uploader_admins_and_coders_rename_a_batch_and_other_people_cannot(harness):
    practice = await practice_with_provider(harness)
    casey, dana, cora = await _people(harness, practice, CASEY, DANA, CORA)
    run = (await _upload(harness, practice, casey, ["2026-11-25"]))["run_id"]

    refused = await _rename(harness, dana, run, "Dana's name")
    own = await _rename(harness, casey, run, "  Monday rounds  ")
    by_coder = await _rename(harness, cora, run, "Monday rounds, checked")
    by_admin = await _rename(harness, practice.admin, run, "Monday rounds")

    assert refused.status_code == 403
    assert [(answer.status_code, answer.json()) for answer in (own, by_coder, by_admin)] == [
        (200, {"id": run, "name": "Monday rounds"}),
        (200, {"id": run, "name": "Monday rounds, checked"}),
        (200, {"id": run, "name": "Monday rounds"}),
    ]
    seen_by = {
        "dana": (await harness.client.get("/api/notes/batches", headers=dana)).json()[0],
        "casey": (await harness.client.get("/api/notes/batches", headers=casey)).json()[0],
    }
    assert {who: (item["name"], item["renamable"]) for who, item in seen_by.items()} == {
        "dana": ("Monday rounds", False),
        "casey": ("Monday rounds", True),
    }
    async with SessionFactory() as db:
        details = (await db.scalars(select(Activity.detail).where(Activity.action == "batch renamed"))).all()
    assert details == [f"batch {run} renamed"] * 3


async def test_a_name_is_trimmed_kept_to_eighty_characters_and_never_empty(harness):
    practice = await practice_with_provider(harness)
    run = (await _upload(harness, practice, practice.admin, ["2026-11-25"]))["run_id"]
    eighty = "B" * 80

    empty = await _rename(harness, practice.admin, run, "   ")
    too_long = await _rename(harness, practice.admin, run, "B" * 81)
    longest = await _rename(harness, practice.admin, run, f"  {eighty}  ")

    assert (empty.status_code, too_long.status_code) == (422, 422)
    assert (longest.status_code, longest.json()["name"]) == (200, eighty)


async def test_a_renamed_batch_names_the_note_and_a_note_of_another_batch_keeps_its_own(harness):
    practice = await practice_with_provider(harness)
    first = await _upload(harness, practice, practice.admin, ["2026-11-24"])
    second = await _upload(harness, practice, practice.admin, ["2026-11-25"])
    await _rename(harness, practice.admin, first["run_id"], "Week one")
    async with SessionFactory() as db:
        notes = dict((await db.execute(select(Note.batch_id, Note.id))).tuples().all())

    renamed = (await harness.client.get(f"/api/notes/{notes[first['batch_id']]}", headers=practice.admin)).json()
    kept = (await harness.client.get(f"/api/notes/{notes[second['batch_id']]}", headers=practice.admin)).json()

    assert renamed["batch"] == {"id": first["run_id"], "name": "Week one"}
    assert kept["batch"] == {"id": second["run_id"], "name": f"Practice's batch · {_today()} · 2"}


async def test_a_later_upload_by_the_same_person_on_the_same_day_is_numbered_in_the_queue_and_on_its_note(harness):
    practice = await practice_with_provider(harness)
    [casey] = await _people(harness, practice, CASEY)
    first = await _upload(harness, practice, casey, ["2026-11-24"])
    second = await _upload(harness, practice, casey, ["2026-11-25"])
    other = await _upload(harness, practice, practice.admin, ["2026-11-25"])
    await _rename(harness, casey, first["run_id"], "Morning rounds")
    async with SessionFactory() as db:
        note_id = await db.scalar(select(Note.id).where(Note.batch_id == second["batch_id"]))

    listed = (await harness.client.get("/api/notes/batches", headers=practice.admin)).json()
    detail = (await harness.client.get(f"/api/notes/{note_id}", headers=practice.admin)).json()

    assert [(item["id"], item["name"]) for item in listed] == [
        (other["run_id"], f"Practice's batch · {_today()}"),
        (second["run_id"], f"Casey's batch · {_today()} · 2"),
        (first["run_id"], "Morning rounds"),
    ]
    assert detail["batch"] == {"id": second["run_id"], "name": f"Casey's batch · {_today()} · 2"}


@pytest.mark.parametrize(
    ("name", "message"),
    [
        ("Monday\x00rounds", CONTROL_REFUSED),
        ("Monday\trounds", CONTROL_REFUSED),
        ("\u200b\u200b", NAME_NEEDED),
        (" \u200d ", NAME_NEEDED),
    ],
)
async def test_a_name_holding_a_control_character_or_nothing_visible_is_refused(harness, name, message):
    practice = await practice_with_provider(harness)
    run = (await _upload(harness, practice, practice.admin, ["2026-11-25"]))["run_id"]

    refused = await _rename(harness, practice.admin, run, name)

    assert (refused.status_code, refused.json()["message"]) == (422, message)


async def test_a_name_joining_an_emoji_with_a_zero_width_joiner_is_kept_as_typed(harness):
    practice = await practice_with_provider(harness)
    run = (await _upload(harness, practice, practice.admin, ["2026-11-25"]))["run_id"]

    renamed = await _rename(harness, practice.admin, run, " Rounds \U0001f469\u200d\u2695\ufe0f ")

    assert (renamed.status_code, renamed.json()["name"]) == (200, "Rounds \U0001f469\u200d\u2695\ufe0f")


async def test_another_practice_cannot_rename_a_batch(harness):
    lakeside = await practice_with_provider(harness)
    hillside = await practice_with_provider(harness, name="Hillside", admin_email="admin@hillside.example.com")
    run = (await _upload(harness, lakeside, lakeside.admin, ["2026-11-25"]))["run_id"]

    assert (await _rename(harness, hillside.admin, run, "Ours")).status_code == 404


async def test_an_admin_voids_every_note_of_a_batch_across_its_groups_and_a_coder_cannot(harness):
    practice = await practice_with_provider(harness)
    [cora] = await _people(harness, practice, CORA)
    sent = await _upload(harness, practice, practice.admin, ["2026-11-24", "2026-11-25"])
    run = sent["run_id"]
    path = f"/api/upload-runs/{run}/void"

    preview = await harness.client.get(f"{path}-preview", headers=practice.admin)
    refused = await harness.client.post(path, headers=cora, json={"reason": "uploaded_twice"})
    voided = await harness.client.post(path, headers=practice.admin, json={"reason": "uploaded_twice"})

    assert preview.json() == {"voidable": 2, "approved": 0, "kept": {}}
    assert refused.status_code == 403
    assert voided.status_code == 200, voided.text
    assert (voided.json()["batch_id"], len(voided.json()["voided"]), voided.json()["refused"]) == (run, 2, [])
    assert (await harness.client.get("/api/notes/batches", headers=practice.admin)).json() == []


async def test_a_day_of_email_intake_the_ehr_and_the_watched_folder_each_make_one_named_batch(harness):
    practice = await practice_with_provider(harness)
    plan = UploadPlan(practice.provider_id, SEEN, "11", "Established patient")
    async with SessionFactory() as db:
        row = await db.get_one(PracticeRow, practice.id)
        for name in ("mailed-1.pdf", "mailed-2.pdf"):
            files = [UploadFile(name, text_pdf(f"{NOTE_TEXT} {name}"), "99215", None)]
            await stage_intake_upload(db, harness.store, row, [(plan, files)])
        pulled = [UploadFile("pulled.pdf", text_pdf(f"{NOTE_TEXT} Pulled."), "99215", None)]
        await stage_intake_upload(db, harness.store, row, [(plan, pulled)], source=FHIR_SOURCE)
        await db.commit()
        dropped = [UploadFile("dropped.pdf", text_pdf(f"{NOTE_TEXT} Dropped."), "99215", None)]
        await create_intake_upload(db, harness.store, row, plan, dropped)

    listed = (await harness.client.get("/api/notes/batches", headers=practice.admin)).json()

    assert [(item["name"], item["total"], item["uploaded_by_name"], item["renamable"]) for item in listed] == [
        (f"Watched folder · {_today()}", 1, None, True),
        (f"EHR pull · {_today()}", 1, None, True),
        (f"Email intake · {_today()}", 2, None, True),
    ]


async def test_a_saved_view_keeps_a_batch_of_this_practice_only(harness):
    lakeside = await practice_with_provider(harness)
    hillside = await practice_with_provider(harness, name="Hillside", admin_email="admin@hillside.example.com")
    ours = (await _upload(harness, lakeside, lakeside.admin, ["2026-11-25"]))["run_id"]
    theirs = (await _upload(harness, hillside, hillside.admin, ["2026-11-25"]))["run_id"]

    def body(name: str, batch: str) -> dict:
        return {"name": name, "filters": {"batch": batch}}

    kept = await harness.client.post("/api/queue-views", headers=lakeside.admin, json=body("This batch", ours))
    earlier = await harness.client.post("/api/queue-views", headers=lakeside.admin, json=body("Old", "earlier"))
    foreign = await harness.client.post("/api/queue-views", headers=lakeside.admin, json=body("Theirs", theirs))

    assert (kept.status_code, kept.json()["filters"]["batch"]) == (200, ours)
    assert (earlier.status_code, foreign.status_code) == (200, 422)


async def test_a_run_is_stamped_written_once_and_never_deleted(harness):
    practice = await practice_with_provider(harness)
    run = (await _upload(harness, practice, practice.admin, ["2026-11-25"]))["run_id"]

    for statement in (
        "UPDATE upload_runs SET channel = 'email' WHERE id = :run",
        "UPDATE upload_runs SET created_at = now() - interval '1 day' WHERE id = :run",
        "DELETE FROM upload_runs WHERE id = :run",
    ):
        async with SessionFactory() as db:
            with pytest.raises(DBAPIError, match="written once|never deleted"):
                await db.execute(text(statement), {"run": run})
    async with SessionFactory() as db:
        await db.execute(text("UPDATE upload_runs SET name = 'Renamed' WHERE id = :run"), {"run": run})
        await db.commit()
        assert await db.scalar(text("SELECT name FROM upload_runs WHERE id = :run"), {"run": run}) == "Renamed"
