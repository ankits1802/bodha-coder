from datetime import date

import pytest
from sqlalchemy import select, update

from app.codes.em import VISIT_RULES_GAP
from app.core.config import get_settings
from app.core.db import SessionFactory
from app.models import Analysis, AnalysisFailure, Note
from app.services.coder_levels import CODER_FILE_BYTES
from app.worker import process_one
from tests.api.audit_helpers import project_id, read_audit_note
from tests.batches import note_ids_by_file
from tests.builders import FILE_NAME, analysis_deps, marisol_report, practice_with_provider, upload_note
from tests.fakes import NOTE_TEXT, ScriptedReviewer, text_pdf

GAP = "Visit levels before 1 Jan 2023 follow the older E/M rules"
OLD_NAME = "2022-03-14 - REYES MARISOL - 99215 - Progress.pdf"


@pytest.mark.parametrize("day", ["2022-09-30", "2022-10-01", "2022-12-31"])
async def test_an_upload_dated_before_the_2023_visit_rules_is_refused_with_the_reason(harness, day):
    practice = await practice_with_provider(harness)

    refused = await upload_note(harness, practice, day=day)
    covered = await upload_note(harness, practice, day="2023-01-01")

    assert GAP == VISIT_RULES_GAP
    assert (refused.status_code, refused.json()["message"]) == (422, f"{FILE_NAME}: {GAP}")
    assert covered.status_code == 200, covered.text


async def test_the_preview_names_the_missing_code_set_for_a_date_read_from_the_file(harness):
    practice = await practice_with_provider(harness)
    files = [("files", (OLD_NAME, text_pdf(NOTE_TEXT), "application/pdf"))]

    preview = await harness.client.post("/api/uploads/preview", headers=practice.admin, files=files)

    [row] = preview.json()
    assert (row["service_date"], row["code_set_gap"]) == ("2022-03-14", GAP)


@pytest.mark.parametrize("day", [date(2022, 3, 14), date(2022, 11, 15)])
async def test_a_note_dated_before_the_2023_visit_rules_fails_before_the_paid_read_and_is_never_retried(
    harness, icd_catalog, day
):
    practice = await practice_with_provider(harness)
    assert (await upload_note(harness, practice)).status_code == 200
    note_id = next(iter((await note_ids_by_file(harness, practice)).values()))
    async with SessionFactory() as db:
        await db.execute(update(Note).where(Note.id == note_id).values(service_date=day))
        await db.commit()
    reviewer = ScriptedReviewer(marisol_report())

    assert await process_one(analysis_deps(harness, icd_catalog, reviewer), get_settings()) is True

    assert reviewer.calls == []
    async with SessionFactory() as db:
        note = await db.get_one(Note, note_id)
        analysis = await db.scalar(select(Analysis).where(Analysis.note_id == note_id))
        failure = await db.scalar(select(AnalysisFailure).where(AnalysisFailure.analysis_id == analysis.id))
    assert (note.status, analysis.status, analysis.error) == ("failed", "failed", GAP)
    assert (failure.error, failure.retried) == (GAP, False)


async def test_claims_to_revert_price_2023_and_2024_notes_with_the_conversion_factor_of_their_day(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    for index, day in enumerate(("2023-06-14", "2024-03-08", "2024-03-09"), start=1):
        await read_audit_note(harness, practice, icd_catalog, project, index, day=day)

    figures = (await harness.client.get(f"/api/audits/{project}", headers=practice.admin)).json()["figures"]

    assert (figures["read"], figures["billed_higher"], figures["unpriced"]) == (3, 3, 0)
    assert figures["revert"] == 155.17


async def test_a_coder_file_well_over_two_megabytes_is_stopped_while_it_streams_in(harness):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    content = b"File name,Code\n" + b"a.pdf,99214\n" * (CODER_FILE_BYTES // 8)

    sent = await harness.client.post(
        f"/api/audits/{project}/coder-levels",
        headers=practice.admin,
        files=[("file", ("coder.csv", content, "text/csv"))],
    )

    assert sent.status_code == 413


async def test_a_coder_file_with_a_nul_byte_is_refused_as_not_a_csv(harness):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)

    sent = await harness.client.post(
        f"/api/audits/{project}/coder-levels",
        headers=practice.admin,
        files=[("file", ("coder.csv", b"File name,Code\na.pdf,99214\x00\n", "text/csv"))],
    )

    assert sent.status_code == 422
    assert sent.json()["message"].startswith("the coder file cannot be read as CSV")
