import hashlib
import io
import json
import zipfile

from sqlalchemy import select

from app.core.db import SessionFactory
from app.models import ChartUsage
from app.services.source_links import SPLIT_AGAIN
from tests.api.billing_helpers import send_event, stripe_state
from tests.builders import practice_with_provider, read_next_note
from tests.sources import CLINIC_PDF, detail, place, placed, split, split_and_made, split_next

ANA_DAY, BEN_DAY = "2026-11-20", "2026-11-21"


async def _split_in_two(harness, icd_catalog, practice) -> tuple[dict, str, str]:
    source = await split_and_made(harness, icd_catalog, practice.admin, [[2, 3], [4]])
    return await _placed_in_two(harness, practice, source)


async def _placed_in_two(harness, practice, source: dict) -> tuple[dict, str, str]:
    ana, ben = source["parts"]
    sent = [placed(ana, practice.provider_id, ANA_DAY), placed(ben, practice.provider_id, BEN_DAY)]
    done = await place(harness, practice.admin, source, sent)
    assert done.status_code == 200, done.text
    source = await detail(harness, practice.admin, source["id"])
    assert source["state"] == "split"
    first, second = (part["note_id"] for part in source["parts"])
    return source, first, second


async def _void(harness, practice, note_ids: list[str]) -> None:
    body = {"note_ids": note_ids, "reason": "split in the wrong place"}
    voided = await harness.client.post("/api/notes/void", headers=practice.admin, json=body)
    assert voided.status_code == 200, voided.text


async def _restore(harness, practice, note_id: str):
    body = {"reason": "voided by mistake"}
    return await harness.client.post(f"/api/notes/{note_id}/restore", headers=practice.admin, json=body)


async def _state(harness, practice, source: dict) -> str:
    return (await detail(harness, practice.admin, source["id"]))["state"]


async def _split_again(harness, icd_catalog, practice, source: dict, notes: list[list[int]]) -> dict:
    waiting = await detail(harness, practice.admin, source["id"])
    asked = await split(harness, practice.admin, waiting, notes)
    assert asked.status_code == 200, asked.text
    assert await split_next(harness, icd_catalog) is True
    return await detail(harness, practice.admin, source["id"])


async def _charged() -> int:
    async with SessionFactory() as db:
        return len((await db.scalars(select(ChartUsage))).all())


async def test_a_split_note_names_its_original_file_and_its_pages(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    source, ana, _ = await _split_in_two(harness, icd_catalog, practice)

    shown = (await harness.client.get(f"/api/notes/{ana}", headers=practice.admin)).json()["note"]["source"]

    assert shown == {"id": source["id"], "pages": [2, 3]}
    original = await harness.client.get(f"/api/sources/{shown['id']}/document", headers=practice.admin)
    assert original.content == CLINIC_PDF


async def test_the_audit_package_records_the_split_without_the_original(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    _, ana, _ = await _split_in_two(harness, icd_catalog, practice)
    await read_next_note(harness, icd_catalog)

    package = await harness.client.post(f"/api/notes/{ana}/audit-package", headers=practice.admin)

    assert package.status_code == 200, package.text
    archive = zipfile.ZipFile(io.BytesIO(package.content))
    record = json.loads(archive.read("split.json"))
    assert record["original_sha256"] == hashlib.sha256(CLINIC_PDF).hexdigest()
    assert (record["original_pages"], record["note_pages"], record["split_revision"]) == (4, [2, 3], 1)
    assert record["confirmed_by"] and record["confirmed_at"]
    assert CLINIC_PDF not in [archive.read(name) for name in archive.namelist()]


async def test_a_file_waits_to_be_split_again_once_all_its_notes_are_voided(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    source, ana, ben = await _split_in_two(harness, icd_catalog, practice)

    await _void(harness, practice, [ana])
    assert await _state(harness, practice, source) == "split"
    await _void(harness, practice, [ben])

    assert await _state(harness, practice, source) == "waiting"


async def test_a_voided_note_can_be_restored_until_its_file_is_split_again(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    source, ana, ben = await _split_in_two(harness, icd_catalog, practice)
    await _void(harness, practice, [ana, ben])

    assert (await _restore(harness, practice, ana)).status_code == 200
    assert await _state(harness, practice, source) == "split"

    await _void(harness, practice, [ana])
    await _split_again(harness, icd_catalog, practice, source, [[1, 2, 3], [4]])
    refused = await _restore(harness, practice, ana)
    assert (refused.status_code, refused.json()["message"]) == (409, SPLIT_AGAIN)


async def test_a_corrected_split_is_charged_only_for_notes_beyond_the_first_count(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    await send_event(harness, "evt_1", stripe_state(practice.id))
    source, ana, ben = await _split_in_two(harness, icd_catalog, practice)
    await read_next_note(harness, icd_catalog)
    await read_next_note(harness, icd_catalog)
    assert await _charged() == 2
    await _void(harness, practice, [ana, ben])
    again = await _split_again(harness, icd_catalog, practice, source, [[1, 2], [3], [4]])
    days = (ANA_DAY, "2026-11-19", BEN_DAY)
    sent = [
        placed(part, practice.provider_id, day, upload_anyway=True)
        for part, day in zip(again["parts"], days, strict=True)
    ]
    done = await place(harness, practice.admin, again, sent)
    assert done.status_code == 200, done.text

    for _ in range(3):
        await read_next_note(harness, icd_catalog)

    assert await _charged() == 3
