from __future__ import annotations

import json
import logging
from datetime import UTC, date, datetime

from app.ai.contracts import ModelReply
from app.core.config import get_settings
from app.core.logging import JsonFormatter
from app.services.costly_notes import COSTLY_LOGGER, COSTLY_NOTE_CENTS
from app.worker import process_one
from tests.api.spend_helpers import FLASH, MeteredReviewer, Run, flash_prices, hq_headers, record_runs, utc
from tests.batches import NoteFile, note_ids_by_file, upload_batch
from tests.builders import FILE_NAME, Harness, analysis_deps, practice_with_provider, upload_note
from tests.fakes import NOTE_TEXT, text_pdf

PATH = "/api/hq/expenditure"
NOVEMBER = {"from": "2026-11-01", "to": "2026-11-30"}
OCTOBER = {"from": "2026-10-01", "to": "2026-10-31"}
OVER, EDGE, CHEAP = "over.pdf", "edge.pdf", "cheap.pdf"


async def costly_practices(harness: Harness) -> tuple[str, dict[str, str], str]:
    lakeside = await practice_with_provider(harness)
    files = [NoteFile(name, text_pdf(f"{NOTE_TEXT} {name}"), "99213") for name in (OVER, EDGE, CHEAP)]
    await upload_batch(harness, lakeside, lakeside.provider_id, date(2026, 11, 3), files)
    hillside = await practice_with_provider(harness, name="Hillside", admin_email="admin@hillside.example.com")
    await upload_note(harness, hillside)
    notes = await note_ids_by_file(harness, lakeside)
    await record_runs(
        notes[OVER],
        [
            Run("superseded", utc("2026-10-30T10:00:00"), 100_000, 10_000, 100_000),
            Run("succeeded", utc("2026-11-05T09:00:00"), 200_000, 20_000, 150_000),
        ],
    )
    await record_runs(notes[EDGE], [Run("succeeded", utc("2026-11-10T09:00:00"), 300_000, 30_000, 200_000)])
    await record_runs(notes[CHEAP], [Run("succeeded", utc("2026-11-12T09:00:00"), 50_000, 5_000, 50_000)])
    hillside_note = (await note_ids_by_file(harness, hillside))[FILE_NAME]
    await record_runs(hillside_note, [Run("succeeded", utc("2026-11-06T08:00:00"), 2_000_000, 0, 1_000_000)])
    return lakeside.id, notes, hillside_note


def shown(costly: dict) -> list[tuple]:
    return [(row["practice_name"], row["note_id"], row["reads"], row["cost_usd"]) for row in costly["items"]]


async def test_hq_lists_every_note_whose_readings_together_cost_more_than_20_cents(harness):
    assert COSTLY_NOTE_CENTS == 20
    lakeside_id, notes, hillside_note = await costly_practices(harness)
    hq = await hq_headers(harness)

    report = (await harness.client.get(PATH, headers=hq, params=NOVEMBER)).json()

    costly = report["costly"]
    assert (costly["threshold_usd"], costly["total"]) == (0.2, 2)
    assert shown(costly) == [("Hillside", hillside_note, 1, 1.0), ("Lakeside", notes[OVER], 2, 0.25)]
    over = costly["items"][1]
    assert (over["practice_id"], over["provider_name"], over["input_tokens"], over["output_tokens"]) == (
        lakeside_id,
        "Elena Varga",
        300_000,
        30_000,
    )
    assert over["last_read_at"] == "2026-11-05T09:00:00+00:00"


async def test_the_range_chooses_the_notes_and_every_reading_counts_toward_the_total(harness):
    lakeside_id, notes, _ = await costly_practices(harness)
    hq = await hq_headers(harness)

    october = (await harness.client.get(PATH, headers=hq, params=OCTOBER)).json()["costly"]
    practice = (await harness.client.get(PATH, headers=hq, params={**NOVEMBER, "practice_id": lakeside_id})).json()

    assert shown(october) == [("Lakeside", notes[OVER], 2, 0.25)]
    assert (practice["costly"]["total"], shown(practice["costly"])) == (1, [("Lakeside", notes[OVER], 2, 0.25)])


async def test_the_overview_counts_this_months_costly_notes(harness):
    practice = await practice_with_provider(harness)
    files = [NoteFile(name, text_pdf(f"{NOTE_TEXT} {name}"), "99213") for name in (OVER, CHEAP)]
    await upload_batch(harness, practice, practice.provider_id, date(2026, 11, 3), files)
    notes = await note_ids_by_file(harness, practice)
    now = datetime.now(UTC)
    await record_runs(notes[OVER], [Run("succeeded", now, 100_000, 10_000, 250_000)])
    await record_runs(notes[CHEAP], [Run("succeeded", now, 100_000, 10_000, 150_000)])

    overview = (await harness.client.get("/api/hq/overview", headers=await hq_headers(harness))).json()

    assert overview["month"]["costly_notes"] == 1


async def test_a_reading_that_takes_a_note_past_20_cents_raises_the_alert_once(harness, icd_catalog, caplog):
    caplog.set_level(logging.WARNING, logger=COSTLY_LOGGER)
    practice = await practice_with_provider(harness)
    await upload_note(harness, practice)
    note_id = (await note_ids_by_file(harness, practice))[FILE_NAME]
    for reading, output_tokens in enumerate((50_000, 20_000, 20_000)):
        if reading:
            await _replace(harness, practice, note_id, reading)
        reviewer = MeteredReviewer((ModelReply("{}", FLASH, 0, output_tokens),))
        assert await process_one(analysis_deps(harness, icd_catalog, reviewer, prices=flash_prices()), get_settings())

    alerts = [json.loads(JsonFormatter().format(record)) for record in caplog.records if record.name == COSTLY_LOGGER]
    assert [(entry["message"], entry["CostlyNotes"], entry["cost_microusd"]) for entry in alerts] == [
        ("note passed the cost alert", 1, 210_000)
    ]
    assert alerts[0]["_aws"]["CloudWatchMetrics"][0]["Metrics"] == [{"Name": "CostlyNotes", "Unit": "Count"}]
    assert NOTE_TEXT not in json.dumps(alerts)


async def _replace(harness: Harness, practice, note_id: str, marker: int) -> None:
    replaced = await harness.client.post(
        f"/api/notes/{note_id}/document",
        headers=practice.admin,
        files={"file": ("visit.pdf", text_pdf(f"{NOTE_TEXT} reading {marker}"), "application/pdf")},
    )
    assert replaced.status_code == 200, replaced.text
