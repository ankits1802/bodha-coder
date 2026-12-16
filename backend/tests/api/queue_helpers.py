from __future__ import annotations

import json

from tests.builders import Harness, Practice
from tests.fakes import NOTE_TEXT, text_pdf


async def upload_days(
    harness: Harness, practice: Practice, headers: dict[str, str], days: list[str], *, run: str | None = None
) -> dict:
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


async def queue_rows(harness: Harness, headers: dict[str, str], **params) -> dict:
    found = await harness.client.get("/api/notes", headers=headers, params=params)
    assert found.status_code == 200, found.text
    return found.json()
