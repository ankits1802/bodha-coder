from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError

from app.core.config import DEFAULT_GEMINI_MODEL
from app.core.db import SessionFactory
from app.models import Analysis
from app.models.file_reads import FileRead
from app.services.expenditure import month_to_date
from tests.api.audit_helpers import PROJECT_NAME, file_for, project_id, upload_into
from tests.api.spend_helpers import UNLISTED, Run, figures, figures_of, hq_headers, record_runs, utc
from tests.batches import NoteFile, add_provider, note_ids_by_file, upload_batch
from tests.builders import BILLED, FILE_NAME, Harness, practice_with_provider, upload_note
from tests.fakes import NOTE_TEXT, text_pdf

PATH = "/api/hq/expenditure"
NOVEMBER = {"from": "2026-11-01", "to": "2026-11-30"}
HADDAD_FIRST = "haddad first.pdf"
HADDAD_SECOND = "haddad second.pdf"


async def november_spend(harness: Harness) -> tuple[str, str]:
    lakeside = await practice_with_provider(harness)
    haddad = await add_provider(harness, lakeside, name="Omar Haddad", specialty=None)
    await upload_note(harness, lakeside)
    files = [NoteFile(name, text_pdf(f"{NOTE_TEXT} {name}"), "99213") for name in (HADDAD_FIRST, HADDAD_SECOND)]
    await upload_batch(harness, lakeside, haddad, date(2026, 11, 20), files)
    hillside = await practice_with_provider(harness, name="Hillside", admin_email="admin@hillside.example.com")
    await upload_note(harness, hillside)
    lakeside_notes = await note_ids_by_file(harness, lakeside)
    hillside_notes = await note_ids_by_file(harness, hillside)
    await record_runs(
        lakeside_notes[FILE_NAME],
        [
            Run("superseded", utc("2026-11-01T00:00:00"), 1_000_000, 100_000, 800_000),
            Run("succeeded", utc("2026-11-30T23:59:59"), 200_000, 50_000, 250_000),
            Run("failed", utc("2026-11-15T12:00:00"), 20_000, 0, 10_000),
        ],
    )
    await record_runs(
        lakeside_notes[HADDAD_FIRST],
        [
            Run("superseded", utc("2026-11-10T09:00:00"), 30_000, 6_000, None, UNLISTED),
            Run("succeeded", utc("2026-11-12T09:00:00"), 0, 0, None, "demo"),
        ],
    )
    await record_runs(
        lakeside_notes[HADDAD_SECOND],
        [
            Run("superseded", utc("2026-10-31T23:59:59"), 999, 999, 3_497),
            Run("superseded", utc("2026-11-20T09:00:00"), 100_000, 10_000, 80_000),
            Run("succeeded", utc("2026-12-01T00:00:00"), 999, 999, 3_497),
        ],
    )
    await record_runs(
        hillside_notes[FILE_NAME], [Run("succeeded", utc("2026-11-05T09:00:00"), 2_000_000, 0, 1_000_000)]
    )
    return lakeside.id, hillside.id


async def test_hq_sees_what_each_practice_and_provider_cost_over_utc_days(harness):
    lakeside_id, hillside_id = await november_spend(harness)
    report = (await harness.client.get(PATH, headers=await hq_headers(harness), params=NOVEMBER)).json()
    assert (report["from"], report["to"], report["time_zone"]) == ("2026-11-01", "2026-11-30", "UTC")
    assert figures_of(report["totals"]) == figures(6, 4, 3_350_000, 166_000, 2.14, None, 1)
    assert report["unpriced_models"] == [UNLISTED]
    lakeside, hillside = report["practices"]
    assert (lakeside["id"], lakeside["name"], lakeside["plan"], lakeside["chart_rate_cents"]) == (
        lakeside_id,
        "Lakeside",
        "per_chart",
        50,
    )
    assert figures_of(lakeside) == figures(5, 3, 1_350_000, 166_000, 1.14, None, 1)
    assert [(provider["name"], figures_of(provider)) for provider in lakeside["providers"]] == [
        ("Elena Varga", figures(3, 1, 1_220_000, 150_000, 1.06, 1.06, 0)),
        ("Omar Haddad", figures(2, 2, 130_000, 16_000, 0.08, None, 1)),
    ]
    assert (hillside["id"], figures_of(hillside)) == (hillside_id, figures(1, 1, 2_000_000, 0, 1.0, 1.0, 0))
    assert [provider["name"] for provider in hillside["providers"]] == ["Elena Varga"]


async def test_spend_on_a_read_set_aside_without_a_finish_time_counts_on_the_day_it_started(harness):
    practice = await practice_with_provider(harness)
    await upload_note(harness, practice)
    note_id = (await note_ids_by_file(harness, practice))[FILE_NAME]
    await record_runs(note_id, [Run("superseded", None, 40_000, 4_000, 30_000)])
    async with SessionFactory() as db:
        started = utc("2026-11-18T10:00:00")
        await db.execute(update(Analysis).where(Analysis.note_id == note_id).values(started_at=started))
        await db.commit()

    report = (await harness.client.get(PATH, headers=await hq_headers(harness), params=NOVEMBER)).json()

    assert figures_of(report["totals"]) == figures(1, 1, 40_000, 4_000, 0.03, 0.03, 0)


async def test_one_practice_can_be_asked_for_alone(harness):
    _, hillside_id = await november_spend(harness)
    hq = await hq_headers(harness)
    report = (await harness.client.get(PATH, headers=hq, params={**NOVEMBER, "practice_id": hillside_id})).json()
    assert [practice["name"] for practice in report["practices"]] == ["Hillside"]
    assert figures_of(report["totals"]) == figures(1, 1, 2_000_000, 0, 1.0, 1.0, 0)
    assert report["unpriced_models"] == []
    missing = await harness.client.get(PATH, headers=hq, params={**NOVEMBER, "practice_id": "no-such-practice"})
    assert missing.status_code == 404


async def test_a_day_outside_the_range_counts_nothing_and_still_lists_every_practice_at_zero(harness):
    lakeside_id, hillside_id = await november_spend(harness)
    report = (
        await harness.client.get(
            PATH, headers=await hq_headers(harness), params={"from": "2026-12-02", "to": "2026-12-31"}
        )
    ).json()
    assert report["unpriced_models"] == []
    assert figures_of(report["totals"]) == figures(0, 0, 0, 0, 0.0, None, 0)
    assert [(practice["id"], practice["name"], practice["providers"]) for practice in report["practices"]] == [
        (hillside_id, "Hillside", []),
        (lakeside_id, "Lakeside", []),
    ]
    assert all(figures_of(practice) == figures(0, 0, 0, 0, 0.0, None, 0) for practice in report["practices"])


async def test_a_practice_with_no_reads_is_shown_at_zero_rather_than_hidden(harness):
    await november_spend(harness)
    quiet = await practice_with_provider(harness, name="Quiet Creek", admin_email="admin@quiet.example.com")
    hq = await hq_headers(harness)
    everyone = (await harness.client.get(PATH, headers=hq, params=NOVEMBER)).json()
    assert [practice["name"] for practice in everyone["practices"]] == ["Lakeside", "Hillside", "Quiet Creek"]
    alone = (await harness.client.get(PATH, headers=hq, params={**NOVEMBER, "practice_id": quiet.id})).json()
    assert [(practice["id"], practice["chart_rate_cents"]) for practice in alone["practices"]] == [(quiet.id, 50)]
    assert figures_of(alone["practices"][0]) == figures(0, 0, 0, 0, 0.0, None, 0)


async def test_only_hq_reads_spend_and_the_range_must_be_whole(harness):
    lakeside = await practice_with_provider(harness)
    assert (await harness.client.get(PATH, params=NOVEMBER)).status_code == 401
    assert (await harness.client.get(PATH, headers=lakeside.admin, params=NOVEMBER)).status_code == 403
    hq = await hq_headers(harness)
    backwards = await harness.client.get(PATH, headers=hq, params={"from": "2026-11-30", "to": "2026-11-01"})
    assert backwards.status_code == 422
    assert (await harness.client.get(PATH, headers=hq, params={"from": "2026-11-01"})).status_code == 422
    assert (
        await harness.client.get(PATH, headers=hq, params={"from": "2026-11-31", "to": "2026-12-01"})
    ).status_code == 422


async def test_the_month_so_far_is_the_spend_report_from_the_first_of_the_month_to_the_day(harness):
    await november_spend(harness)
    async with SessionFactory() as db:
        whole = await month_to_date(db, date(2026, 11, 30))
        early = await month_to_date(db, date(2026, 11, 11))
    assert whole == {"from": "2026-11-01", "to": "2026-11-30", "cost_usd": 2.14, "unpriced_analyses": 1}
    assert early == {"from": "2026-11-01", "to": "2026-11-11", "cost_usd": 1.8, "unpriced_analyses": 1}


async def test_a_practice_s_spend_is_split_between_regular_work_and_each_audit_project(harness):
    practice = await practice_with_provider(harness)
    await upload_note(harness, practice)
    project = await project_id(harness, practice)
    audited = file_for(1)
    assert (await upload_into(harness, practice, project, {audited: BILLED})).status_code == 200
    notes = await note_ids_by_file(harness, practice)
    listed = await harness.client.get(f"/api/audits/{project}/notes", headers=practice.admin)
    audited_id = next(item["id"] for item in listed.json()["items"] if item["file_name"] == audited)
    await record_runs(notes[FILE_NAME], [Run("succeeded", utc("2026-11-05T09:00:00"), 200_000, 0, 100_000)])
    await record_runs(
        audited_id,
        [
            Run("superseded", utc("2026-11-06T09:00:00"), 400_000, 0, 200_000),
            Run("succeeded", utc("2026-11-07T09:00:00"), 400_000, 0, 200_000),
        ],
    )

    hq = await hq_headers(harness)
    report = await harness.client.get(PATH, headers=hq, params={**NOVEMBER, "practice_id": practice.id})

    [row] = report.json()["practices"]
    assert [(item["project_id"], item["project_name"], item["analyses"], item["cost_usd"]) for item in row["work"]] == [
        (None, None, 1, 0.1),
        (project, PROJECT_NAME, 2, 0.4),
    ]
    assert [(item["name"], item["analyses"], item["cost_usd"]) for item in row["providers"]] == [
        ("Elena Varga", 3, 0.5)
    ]


NO_READS = {"reads": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0, "unpriced_reads": 0}


def _around_today() -> dict[str, str]:
    today = datetime.now(UTC).date()
    return {"from": (today - timedelta(days=1)).isoformat(), "to": (today + timedelta(days=1)).isoformat()}


async def _add_reads(practice_id: str, costs: list[int | None]) -> None:
    async with SessionFactory() as db:
        for number, cost in enumerate(costs):
            db.add(
                FileRead(
                    practice_id=practice_id,
                    file_sha256=f"{number:064d}",
                    request_sha256=f"{number + 100:064d}",
                    prompt_version="2026.12.16",
                    model=DEFAULT_GEMINI_MODEL,
                    input_tokens=3_000,
                    output_tokens=300,
                    cost_microusd=cost,
                    answer={},
                )
            )
        await db.commit()


async def test_reading_uploaded_files_is_counted_apart_for_the_range_and_the_practices_asked_for(harness):
    lakeside = await practice_with_provider(harness)
    hillside = await practice_with_provider(harness, name="Hillside", admin_email="admin@hillside.example.com")
    await _add_reads(lakeside.id, [2_400, 3_600])
    await _add_reads(hillside.id, [None])
    hq = await hq_headers(harness)

    everyone = (await harness.client.get(PATH, headers=hq, params=_around_today())).json()
    alone = (await harness.client.get(PATH, headers=hq, params={**_around_today(), "practice_id": hillside.id})).json()
    earlier = (await harness.client.get(PATH, headers=hq, params=NOVEMBER)).json()

    assert everyone["file_reads"] == {
        "reads": 3,
        "input_tokens": 9_000,
        "output_tokens": 900,
        "cost_usd": 0.01,
        "unpriced_reads": 1,
    }
    assert alone["file_reads"] == {
        "reads": 1,
        "input_tokens": 3_000,
        "output_tokens": 300,
        "cost_usd": 0.0,
        "unpriced_reads": 1,
    }
    assert earlier["file_reads"] == NO_READS
    assert figures_of(everyone["totals"]) == figures(0, 0, 0, 0, 0.0, None, 0)


async def test_a_preview_records_what_reading_the_file_cost_once_however_often_it_is_previewed(harness, file_model):
    file_model.model = DEFAULT_GEMINI_MODEL
    practice = await practice_with_provider(harness)
    sent = [("files", ("visit.pdf", text_pdf(NOTE_TEXT), "application/pdf"))]

    for _ in range(2):
        previewed = await harness.client.post("/api/uploads/preview", headers=practice.admin, files=sent)
        assert previewed.status_code == 200, previewed.text

    async with SessionFactory() as db:
        rows = (await db.scalars(select(FileRead).where(FileRead.practice_id == practice.id))).all()
    assert [(row.model, row.input_tokens, row.output_tokens, row.cost_microusd) for row in rows] == [
        (DEFAULT_GEMINI_MODEL, 3_000, 300, 2_400)
    ]
    assert file_model.names == ["visit.pdf"]
    report = (await harness.client.get(PATH, headers=await hq_headers(harness), params=_around_today())).json()
    assert report["file_reads"] == {
        "reads": 1,
        "input_tokens": 3_000,
        "output_tokens": 300,
        "cost_usd": 0.0,
        "unpriced_reads": 0,
    }


@pytest.mark.parametrize("statement", ["UPDATE file_reads SET input_tokens = 0", "DELETE FROM file_reads"])
async def test_a_recorded_file_read_is_never_changed_or_removed(harness, statement):
    practice = await practice_with_provider(harness)
    await _add_reads(practice.id, [2_400])

    async with SessionFactory() as db:
        with pytest.raises(DBAPIError) as refused:
            await db.execute(text(statement))

    assert "append-only rows never change" in str(refused.value)
    async with SessionFactory() as db:
        kept = (await db.scalars(select(FileRead.input_tokens).where(FileRead.practice_id == practice.id))).all()
    assert kept == [3_000]


async def test_the_month_so_far_also_counts_the_reading_of_uploaded_files(harness):
    practice = await practice_with_provider(harness)
    await _add_reads(practice.id, [30_000, None])

    async with SessionFactory() as db:
        month = await month_to_date(db, datetime.now(UTC).date())

    assert (month["cost_usd"], month["unpriced_analyses"]) == (0.03, 1)
