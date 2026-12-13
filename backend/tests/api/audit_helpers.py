from __future__ import annotations

import json

from httpx import Response

from app.ai.contracts import ReviewReport
from app.core.db import SessionFactory
from app.models import Note
from tests.api.quality_helpers import read_as
from tests.builders import BILLED, Harness, Practice, marisol_report, patient_named, read_next_note
from tests.fakes import NOTE_TEXT, text_pdf

PROJECT_NAME = "Two-year chart review"
SERVICE_DAY = "2026-10-14"


async def new_project(
    harness: Harness,
    practice: Practice,
    *,
    codes: list[str] | None = None,
    starts_on: str = "2026-01-01",
    ends_on: str = "2026-12-31",
    headers: dict[str, str] | None = None,
) -> Response:
    return await harness.client.post(
        "/api/audits",
        headers=headers or practice.admin,
        json={
            "name": PROJECT_NAME,
            "provider_id": practice.provider_id,
            "starts_on": starts_on,
            "ends_on": ends_on,
            "billed_codes": codes,
        },
    )


async def project_id(harness: Harness, practice: Practice, *, codes: list[str] | None = None) -> str:
    created = await new_project(harness, practice, codes=codes)
    assert created.status_code == 200, created.text
    return created.json()["id"]


async def upload_into(
    harness: Harness,
    practice: Practice,
    project: str,
    files: dict[str, str],
    *,
    day: str = SERVICE_DAY,
    headers: dict[str, str] | None = None,
) -> Response:
    return await harness.client.post(
        "/api/uploads",
        headers=headers or practice.admin,
        data={
            "service_date": day,
            "place_code": "11",
            "visit_type": "Established patient",
            "project_id": project,
            "details": json.dumps([{"billed": billed} for billed in files.values()]),
        },
        files=[("files", (name, text_pdf(f"{NOTE_TEXT} {name}"), "application/pdf")) for name in files],
    )


def file_for(index: int, billed: str = BILLED, day: str = SERVICE_DAY) -> str:
    return f"{day} - {patient_named(index)} - {billed.split(',')[0]} - Visit {index}.pdf"


async def read_audit_note(
    harness: Harness,
    practice: Practice,
    icd_catalog,
    project: str,
    index: int,
    *,
    report: ReviewReport | None = None,
    billed: str = BILLED,
    day: str = SERVICE_DAY,
) -> str:
    name = file_for(index, billed, day)
    uploaded = await upload_into(harness, practice, project, {name: billed}, day=day)
    assert uploaded.status_code == 200, uploaded.text
    await read_next_note(harness, icd_catalog, read_as(report or marisol_report(), patient_named(index)))
    listing = await harness.client.get(f"/api/audits/{project}/notes", headers=practice.admin)
    return next(item["id"] for item in listing.json()["items"] if item["file_name"] == name)


async def stored_note(note_id: str) -> Note:
    async with SessionFactory() as db:
        return await db.get_one(Note, note_id)
