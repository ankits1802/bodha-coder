from __future__ import annotations

from sqlalchemy import select

from app.core.db import SessionFactory
from app.models import AddendumRequest
from app.models.review_rounds import AGREED
from tests.api.quality_helpers import matching_report, read_lower_billed_note, read_note
from tests.api.review_helpers import review_settings
from tests.builders import Harness, Practice, practice_with_provider

ROUNDS = "/api/rounds"
GREEN = {"level_group": "level_correct"}
ORANGE = {"level_group": "billed_lower"}


async def green_notes(harness: Harness, icd_catalog, count: int) -> tuple[Practice, list[str]]:
    practice = await practice_with_provider(harness)
    ids = [await read_note(harness, practice, icd_catalog, index, matching_report()) for index in range(1, count + 1)]
    return practice, ids


async def orange_notes(harness: Harness, icd_catalog, count: int, **settings) -> tuple[Practice, list[str]]:
    practice = await practice_with_provider(harness)
    assert (await review_settings(harness, practice, ask_lower_acceptance=False, **settings)).status_code == 200
    ids = [await read_lower_billed_note(harness, practice, icd_catalog, index) for index in range(1, count + 1)]
    return practice, ids


async def draw(harness: Harness, practice: Practice, body: dict[str, str]) -> dict:
    drawn = await harness.client.post(ROUNDS, headers=practice.admin, json=body)
    assert drawn.status_code == 200, drawn.text
    return drawn.json()["round"]


async def group_view(harness: Harness, practice: Practice, group: str = "level_correct") -> dict:
    view = await harness.client.get(f"{ROUNDS}/{group}", headers=practice.admin)
    assert view.status_code == 200, view.text
    return view.json()


async def check(harness: Harness, practice: Practice, round_id: str, note_id: str, *, result: str) -> dict:
    checked = await harness.client.post(
        f"{ROUNDS}/{round_id}/samples/{note_id}", headers=practice.admin, json={"result": result}
    )
    assert checked.status_code == 200, checked.text
    return checked.json()


async def check_all(harness: Harness, practice: Practice, round_: dict) -> dict:
    view: dict = {}
    for sample in round_["samples"]:
        view = await check(harness, practice, round_["id"], sample["note_id"], result=AGREED)
    return view


async def approve_round(harness: Harness, practice: Practice, round_id: str) -> dict:
    approved = await harness.client.post(f"{ROUNDS}/{round_id}/approve", headers=practice.admin)
    assert approved.status_code == 200, approved.text
    return approved.json()


async def approve_together(harness: Harness, practice: Practice, note_ids: list[str]) -> list[str]:
    approved = await harness.client.post("/api/notes/approve", headers=practice.admin, json={"note_ids": note_ids})
    assert approved.status_code == 200, approved.text
    return approved.json()["approved"]


async def level_requests() -> list[AddendumRequest]:
    async with SessionFactory() as db:
        rows = await db.scalars(
            select(AddendumRequest)
            .where(AddendumRequest.purpose == "level_change")
            .order_by(AddendumRequest.created_at)
        )
        return list(rows.all())
