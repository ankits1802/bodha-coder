import json
from datetime import date, timedelta

from sqlalchemy import func, select

from app.core.config import UPLOAD_REQUEST_FILES, UPLOAD_REQUEST_MB
from app.core.db import SessionFactory
from app.models import Batch, Note
from tests.builders import practice_with_provider
from tests.fakes import NOTE_TEXT, text_pdf

PLACE = "11"
VISIT = "Established patient"
TOO_MANY = "too many files. maximum number of files is 100."


def note_part(name: str) -> tuple[str, tuple[str, bytes, str]]:
    return ("files", (name, text_pdf(f"{NOTE_TEXT} {name}"), "application/pdf"))


def placed(provider_id: str, day: str) -> dict:
    return {"billed": "99213", "visit_type": None, "provider_id": provider_id, "service_date": day, "place_code": PLACE}


async def send(harness, practice, files: dict[str, str], *, continuing: list[str] | None = None):
    details = [placed(practice.provider_id, day) for day in files.values()]
    data: dict = {"visit_type": VISIT, "details": json.dumps(details)}
    if continuing:
        data["continue_batches"] = continuing
    return await harness.client.post(
        "/api/uploads", headers=practice.admin, data=data, files=[note_part(name) for name in files]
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
    first = await send(harness, practice, {"a.pdf": "2026-11-24", "b.pdf": "2026-11-24"})
    assert first.status_code == 200, first.text
    [opened] = first.json()["batch_ids"]

    second = await send(
        harness, practice, {"c.pdf": "2026-11-24", "d.pdf": "2026-11-23"}, continuing=first.json()["batch_ids"]
    )

    assert second.status_code == 200, second.text
    assert second.json()["batch_ids"][0] == opened
    assert len(second.json()["batch_ids"]) == 2
    history = (await harness.client.get("/api/batches", headers=practice.admin)).json()["items"]
    assert sorted((row["service_date"], row["counts"]["queued"]) for row in history) == [
        ("2026-11-23", 1),
        ("2026-11-24", 3),
    ]


async def test_an_upload_adds_only_to_its_own_practices_batches_and_stores_nothing_otherwise(harness):
    lakeside = await practice_with_provider(harness)
    harbor = await practice_with_provider(harness, name="Harbor", admin_email="admin@harbor.example.com")
    opened = await send(harness, lakeside, {"a.pdf": "2026-11-24"})
    assert opened.status_code == 200, opened.text

    for batch_ids in (opened.json()["batch_ids"], ["00000000-0000-4000-8000-000000000000"]):
        refused = await send(harness, harbor, {"b.pdf": "2026-11-24"}, continuing=batch_ids)
        assert (refused.status_code, refused.json()["message"]) == (404, "batch not found")
    assert await stored_counts(harbor.id) == (0, 0)


async def test_today_lists_the_latest_uploads_whatever_their_date_of_service_and_sums_the_rest(harness):
    practice = await practice_with_provider(harness)
    old_days = [(date(2023, 12, 1) + timedelta(days=n)).isoformat() for n in range(8)]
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
