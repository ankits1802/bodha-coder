import json
from datetime import timedelta

from sqlalchemy import func, select

from app.codes.service_dates import first_readable_date
from app.core.config import UPLOAD_REQUEST_FILES, UPLOAD_REQUEST_MB
from app.core.db import SessionFactory
from app.models import Batch, Note
from tests.builders import invite_member, practice_with_provider, sign_in
from tests.fakes import NOTE_TEXT, text_pdf

PLACE = "11"
VISIT = "Established patient"
TOO_MANY = "too many files. maximum number of files is 100."
RUN = "5b0e6a1c-3f4d-4c2a-9e8b-7d6c5b4a3f21"
SAM = "sam@lakeside.example.com"


def note_part(name: str) -> tuple[str, tuple[str, bytes, str]]:
    return ("files", (name, text_pdf(f"{NOTE_TEXT} {name}"), "application/pdf"))


def placed(provider_id: str, day: str) -> dict:
    return {"billed": "99213", "visit_type": None, "provider_id": provider_id, "service_date": day, "place_code": PLACE}


async def send(harness, practice, files: dict[str, str], *, run: str | None = None, headers=None):
    details = [placed(practice.provider_id, day) for day in files.values()]
    data: dict = {"visit_type": VISIT, "details": json.dumps(details)}
    if run:
        data["upload_run"] = run
    return await harness.client.post(
        "/api/uploads", headers=headers or practice.admin, data=data, files=[note_part(name) for name in files]
    )


async def stored_counts(practice_id: str) -> tuple[int, int]:
    async with SessionFactory() as db:
        batches = await db.scalar(select(func.count()).select_from(Batch).where(Batch.practice_id == practice_id))
        notes = await db.scalar(select(func.count()).select_from(Note).where(Note.practice_id == practice_id))
    return batches or 0, notes or 0


async def test_one_request_takes_at_most_100_files_and_refuses_more_before_reading_any(harness):
    practice = await practice_with_provider(harness)
    assert UPLOAD_REQUEST_FILES == 100
    parts = [note_part(f"visit-{n:03}.pdf") for n in range(101)]

    previewed = await harness.client.post("/api/uploads/preview", headers=practice.admin, files=parts)
    uploaded = await send(harness, practice, {f"visit-{n:03}.pdf": "2026-11-24" for n in range(101)})

    assert (previewed.status_code, previewed.json()["message"]) == (400, TOO_MANY)
    assert (uploaded.status_code, uploaded.json()["message"]) == (400, TOO_MANY)
    assert await stored_counts(practice.id) == (0, 0)


async def test_one_request_of_exactly_100_files_is_previewed(harness):
    practice = await practice_with_provider(harness)
    parts = [note_part(f"visit-{n:03}.pdf") for n in range(100)]

    previewed = await harness.client.post("/api/uploads/preview", headers=practice.admin, files=parts)

    assert previewed.status_code == 200, previewed.text
    assert len(previewed.json()) == 100


async def test_a_request_body_over_100_mb_is_refused_before_it_is_read(harness):
    practice = await practice_with_provider(harness)
    declared = {
        **practice.admin,
        "content-type": "multipart/form-data; boundary=limit",
        "content-length": str(UPLOAD_REQUEST_MB * 1024 * 1024 + 1),
    }

    for path in ("/api/uploads/preview", "/api/uploads"):
        refused = await harness.client.post(path, headers=declared, content=b"--limit--\r\n")
        assert refused.status_code == 413, path
    assert await stored_counts(practice.id) == (0, 0)


async def test_a_later_part_of_one_upload_adds_to_the_batch_an_earlier_part_opened(harness):
    practice = await practice_with_provider(harness)
    first = await send(harness, practice, {"a.pdf": "2026-11-24", "b.pdf": "2026-11-24"}, run=RUN)
    assert first.status_code == 200, first.text
    [opened] = first.json()["batch_ids"]

    second = await send(harness, practice, {"c.pdf": "2026-11-24", "d.pdf": "2026-11-23"}, run=RUN)

    assert second.status_code == 200, second.text
    assert second.json()["batch_ids"][0] == opened
    assert len(second.json()["batch_ids"]) == 2
    history = (await harness.client.get("/api/batches", headers=practice.admin)).json()["items"]
    assert sorted((row["service_date"], row["counts"]["queued"]) for row in history) == [
        ("2026-11-23", 1),
        ("2026-11-24", 3),
    ]


async def test_a_retry_of_a_stored_request_answers_as_the_first_did_and_the_next_part_joins_its_batch(harness):
    practice = await practice_with_provider(harness)
    day = {"a.pdf": "2026-11-24", "b.pdf": "2026-11-24"}
    first = await send(harness, practice, day, run=RUN)
    assert first.status_code == 200, first.text
    [opened] = first.json()["batch_ids"]

    retried = await send(harness, practice, day, run=RUN)
    following = await send(harness, practice, {"c.pdf": "2026-11-24"}, run=RUN)

    expected = {
        "batch_id": opened,
        "batch_ids": [opened],
        "run_id": RUN,
        "accepted": ["a.pdf", "b.pdf"],
        "duplicates": [],
        "same_visits": [],
        "outside_codes": [],
    }
    assert first.json() == expected
    assert (retried.status_code, retried.json()) == (200, expected)
    assert following.json()["batch_ids"] == [opened]
    assert await stored_counts(practice.id) == (1, 3)


async def test_a_file_stored_before_the_run_stays_already_uploaded_when_the_run_sends_it_again(harness):
    practice = await practice_with_provider(harness)
    assert (await send(harness, practice, {"a.pdf": "2026-11-24"})).status_code == 200

    first = await send(harness, practice, {"a.pdf": "2026-11-24", "b.pdf": "2026-11-24"}, run=RUN)
    retried = await send(harness, practice, {"a.pdf": "2026-11-24", "b.pdf": "2026-11-24"}, run=RUN)
    alone = await send(harness, practice, {"a.pdf": "2026-11-24"}, run=RUN)

    [opened] = first.json()["batch_ids"]
    expected = {
        "batch_id": opened,
        "batch_ids": [opened],
        "run_id": RUN,
        "accepted": ["b.pdf"],
        "duplicates": ["a.pdf"],
        "same_visits": [],
        "outside_codes": [],
    }
    assert first.json() == expected
    assert retried.json() == expected
    assert alone.json() == {
        "batch_id": None,
        "batch_ids": [],
        "run_id": RUN,
        "accepted": [],
        "duplicates": ["a.pdf"],
        "same_visits": [],
        "outside_codes": [],
    }
    assert await stored_counts(practice.id) == (2, 2)


async def test_a_run_another_person_or_practice_opened_is_refused_and_stores_nothing(harness):
    lakeside = await practice_with_provider(harness)
    await invite_member(harness, lakeside, name="Sam Patel", email=SAM, role="coder")
    sam = await sign_in(harness.client, SAM, secret_box=lakeside.secrets)
    harbor = await practice_with_provider(harness, name="Harbor", admin_email="admin@harbor.example.com")
    opened = await send(harness, lakeside, {"a.pdf": "2026-11-24"}, run=RUN)

    from_sam = await send(harness, lakeside, {"b.pdf": "2026-11-24"}, run=RUN, headers=sam)
    from_harbor = await send(harness, harbor, {"c.pdf": "2026-11-24"}, run=RUN)

    assert opened.status_code == 200 and opened.json()["batch_id"] is not None
    refused = "this upload run belongs to another upload"
    assert [(item.status_code, item.json()["message"]) for item in (from_sam, from_harbor)] == [(422, refused)] * 2
    assert await stored_counts(lakeside.id) == (1, 1)
    assert await stored_counts(harbor.id) == (0, 0)


async def test_a_run_that_is_not_a_uuid_is_refused_and_nothing_is_stored(harness):
    practice = await practice_with_provider(harness)

    refused = await send(harness, practice, {"a.pdf": "2026-11-24"}, run="batch-1")

    assert refused.status_code == 422
    assert await stored_counts(practice.id) == (0, 0)


async def test_today_lists_the_latest_uploads_whatever_their_date_of_service_and_sums_the_rest(harness):
    practice = await practice_with_provider(harness)
    old_days = [(first_readable_date() + timedelta(days=n)).isoformat() for n in range(8)]
    sent = await send(harness, practice, {f"old-{n}.pdf": day for n, day in enumerate(old_days)})
    assert sent.status_code == 200, sent.text

    today = (await harness.client.get("/api/today", headers=practice.admin)).json()

    assert [row["service_date"] for row in today["batches"]] == old_days[:1:-1]
    assert [row["counts"] for row in today["batches"]] == [{"queued": 1}] * 6
    assert today["more_batches"] == {"batches": 2, "counts": {"queued": 2}}


async def test_today_has_no_more_batches_when_every_recent_upload_is_shown(harness):
    practice = await practice_with_provider(harness)
    assert (await send(harness, practice, {"a.pdf": "2026-11-24"})).status_code == 200

    today = (await harness.client.get("/api/today", headers=practice.admin)).json()

    assert [row["service_date"] for row in today["batches"]] == ["2026-11-24"]
    assert today["more_batches"] is None
