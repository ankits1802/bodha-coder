from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, select, update

from app.ai.audit import AuditChecklistOutput
from app.ai.contracts import EmReview, ReviewReport
from app.ai.outside_ai import OutsideAiTool
from app.core.config import get_settings
from app.core.db import SessionFactory
from app.models import Analysis, Note, PassageCluster
from app.services.analysis import claim_next
from app.services.copied_text import count_new_patterns
from app.services.job_control import fair_candidates
from app.services.outside_ai_report import count_new_outside_ai
from app.services.remittance_835 import ClaimPayment, ServicePayment
from app.services.remittance_matching import matching_note
from app.worker import process_one
from tests.api.audit_helpers import file_for, project_id, read_audit_note, upload_into
from tests.api.spend_helpers import hq_headers
from tests.batches import NoteFile, add_provider, lines_pdf, note_ids_by_file, pages_pdf, upload_batch
from tests.builders import BILLED, analysis_deps, practice_with_provider, upload_note
from tests.fakes import NOTE_TEXT, ScriptedReviewer, text_pdf

REPORT = ReviewReport(em=EmReview(code="99214", basis="Time", time_minutes=35, justification="Time documented."))
PLAN = [
    "Advanced dementia with dependence in all activities of daily living. Staff to continue",
    "redirection, offer finger foods at every meal and weigh weekly. Continue the current",
    "care plan and reassess at the next visit.",
]
CHAT_FOOTER = "https://chatgpt.com/c/6751a2b3-1c2d 1/1"
DRAFTED = REPORT.model_copy(
    update={
        "audit": AuditChecklistOutput(
            requiredElements=[],
            codingCompliance=[],
            cmsCDICompliance=[],
            riskAreas=[],
            overallComplianceScore=100,
            auditSummary="",
            outsideAiTool=OutsideAiTool(drafted=True, quote=CHAT_FOOTER),
        )
    }
)
VISITS = {
    "A": (date(2026, 11, 2), "Ana Diaz"),
    "B": (date(2026, 11, 9), "Ben Cole"),
    "C": (date(2026, 11, 16), "Cara Lim"),
    "D": (date(2026, 11, 23), "Dan Ruiz"),
}


def _plan_note(marker: str) -> NoteFile:
    day, patient = VISITS[marker]
    lines = [
        "Lakeside Nursing Center progress note",
        f"Patient: {patient}",
        "History of present illness:",
        f"Seen for routine follow-up, visit marker {marker}.",
        "Assessment and plan:",
        *PLAN,
        "Electronically signed by the attending provider",
    ]
    return NoteFile(f"{day.isoformat()} - {patient} - 99214 - Progress.pdf", lines_pdf(lines), "99214")


async def _read(harness, icd_catalog, count: int, report: ReviewReport = REPORT) -> None:
    deps = analysis_deps(harness, icd_catalog, ScriptedReviewer(report))
    for _ in range(count):
        assert await process_one(deps, get_settings()) is True


async def _set(note_id: str, **values) -> None:
    async with SessionFactory() as db:
        await db.execute(update(Note).where(Note.id == note_id).values(**values))
        await db.commit()


async def _matched(practice_id: str, claims: tuple[ClaimPayment, ...], line: ServicePayment) -> list[str | None]:
    async with SessionFactory() as db:
        return [await matching_note(db, practice_id, claim, line) for claim in claims]


async def _audit_ids(harness, practice, project: str) -> dict[str, str]:
    listing = await harness.client.get(f"/api/audits/{project}/notes", headers=practice.admin)
    return {item["file_name"]: item["id"] for item in listing.json()["items"]}


async def test_a_pdf_an_audit_holds_goes_into_regular_work_and_each_scope_keeps_its_own_duplicates(harness):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    name = file_for(1)
    body = f"{NOTE_TEXT} {name}"
    assert (await upload_into(harness, practice, project, {name: BILLED})).json()["accepted"] == [name]

    preview = await harness.client.post(
        "/api/uploads/preview", headers=practice.admin, files=[("files", (name, text_pdf(body), "application/pdf"))]
    )
    regular = await upload_note(harness, practice, file_name=name, body=body)
    regular_again = await upload_note(harness, practice, file_name=name, body=body)
    audit_again = await upload_into(harness, practice, project, {name: BILLED})

    assert preview.json()[0]["duplicate"] is False
    assert (regular.json()["accepted"], regular.json()["duplicates"]) == ([name], [])
    assert regular_again.json()["duplicates"] == [name]
    assert (audit_again.json()["accepted"], audit_again.json()["duplicates"]) == ([], [name])


async def test_a_remittance_matches_regular_work_and_never_an_audit_note(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    note_id = await read_audit_note(harness, practice, icd_catalog, await project_id(harness, practice), 1)
    async with SessionFactory() as db:
        note = await db.get_one(Note, note_id)
    line = ServicePayment("99215", "99215", 20000, 15000, note.service_date, ())
    claim = ClaimPayment("not-a-note", "1", 20000, 15000, None, None, note.patient_name, None, None, (), (line,))
    by_reference = ClaimPayment(note_id[:8], "1", 20000, 15000, None, None, None, None, None, (), (line,))

    assert await _matched(practice.id, (claim, by_reference), line) == [None, None]
    await _set(note_id, project_id=None)
    assert await _matched(practice.id, (claim, by_reference), line) == [note_id, note_id]


async def test_read_again_queues_regular_failures_only_unless_an_audit_note_is_named(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    audit_id = await read_audit_note(harness, practice, icd_catalog, await project_id(harness, practice), 1)
    assert (await upload_note(harness, practice)).status_code == 200
    await _read(harness, icd_catalog, 1)
    regular_id = next(iter((await note_ids_by_file(harness, practice)).values()))
    for note_id in (audit_id, regular_id):
        await _set(note_id, status="failed")

    every = await harness.client.post("/api/notes/retry", headers=practice.admin, json={"note_ids": None})
    named = await harness.client.post("/api/notes/retry", headers=practice.admin, json={"note_ids": [audit_id]})

    assert every.json()["queued"] == [regular_id]
    assert named.json()["queued"] == [audit_id]


async def test_a_regular_note_is_read_before_an_older_audit_backfill_of_its_practice(harness):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    assert (
        await upload_into(harness, practice, project, {file_for(1): BILLED, file_for(2): BILLED})
    ).status_code == 200
    assert (await upload_note(harness, practice)).status_code == 200
    regular_id = next(iter((await note_ids_by_file(harness, practice)).values()))

    async with SessionFactory() as db:
        [first] = await fair_candidates(db)
        assert (await db.get_one(Analysis, first)).note_id == regular_id
    async with SessionFactory() as db:
        claimed = await claim_next(db)
    assert claimed is not None and claimed.note_id == regular_id


async def test_audit_notes_neither_raise_copied_text_on_regular_notes_nor_count_in_the_morning_email(
    harness, icd_catalog
):
    started = datetime.now(UTC) - timedelta(minutes=1)
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    for marker in "ABC":
        day, _ = VISITS[marker]
        await upload_batch(harness, practice, practice.provider_id, day, [_plan_note(marker)], project_id=project)
    await _read(harness, icd_catalog, 3)
    await upload_batch(harness, practice, practice.provider_id, VISITS["D"][0], [_plan_note("D")])
    await _read(harness, icd_catalog, 1)
    regular_id = next(iter((await note_ids_by_file(harness, practice)).values()))
    audit_ids = await _audit_ids(harness, practice, project)

    regular = await harness.client.get(f"/api/notes/{regular_id}", headers=practice.admin)
    third = await harness.client.get(f"/api/notes/{audit_ids[_plan_note('C').name]}", headers=practice.admin)

    assert not [item for item in regular.json()["findings"] if item["key"].startswith("copied_text:")]
    assert [item for item in third.json()["findings"] if item["key"].startswith("copied_text:")]
    async with SessionFactory() as db:
        assert await count_new_patterns(db, practice.id, since=started) == 0


async def test_an_audit_note_drafted_in_an_outside_ai_tool_is_not_counted_for_the_morning_email(harness, icd_catalog):
    started = datetime.now(UTC) - timedelta(minutes=1)
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    day = VISITS["A"][0]
    drafted = NoteFile(
        f"{day.isoformat()} - Ana Diaz - 99214 - Progress.pdf", pages_pdf([[*PLAN, CHAT_FOOTER]]), "99214"
    )
    await upload_batch(harness, practice, practice.provider_id, day, [drafted], project_id=project)
    await _read(harness, icd_catalog, 1, DRAFTED)
    note_id = (await _audit_ids(harness, practice, project))[drafted.name]

    async with SessionFactory() as db:
        assert await count_new_outside_ai(db, practice.id, since=started) == 0
    await _set(note_id, project_id=None)
    async with SessionFactory() as db:
        assert await count_new_outside_ai(db, practice.id, since=started) == 1


async def test_the_copied_text_month_report_lists_regular_notes_only(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    for marker in "ABC":
        day, _ = VISITS[marker]
        await upload_batch(harness, practice, practice.provider_id, day, [_plan_note(marker)])
    await _read(harness, icd_catalog, 3)
    await upload_batch(harness, practice, practice.provider_id, VISITS["D"][0], [_plan_note("D")], project_id=project)
    await _read(harness, icd_catalog, 1)
    audited = (await _audit_ids(harness, practice, project))[_plan_note("D").name]

    listing = await harness.client.get(
        "/api/compliance/copied-text", headers=practice.admin, params={"month": "2026-11"}
    )

    [provider] = listing.json()["providers"]
    assert provider["notes"] == 3
    for pattern in provider["patterns"]:
        shown = await harness.client.get(
            f"/api/compliance/copied-text/{pattern['cluster_id']}",
            headers=practice.admin,
            params={"provider_id": practice.provider_id},
        )
        assert audited not in [note["id"] for note in shown.json()["notes"]]
        assert pattern["notes"] == 3


async def test_a_provider_day_counts_only_the_notes_of_its_own_scope(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    day, _ = VISITS["A"]
    await upload_batch(harness, practice, practice.provider_id, day, [_plan_note("A")])
    await upload_batch(harness, practice, practice.provider_id, day, [_plan_note("A")], project_id=project)
    await _read(harness, icd_catalog, 2)
    regular_id = next(iter((await note_ids_by_file(harness, practice)).values()))
    audited = (await _audit_ids(harness, practice, project))[_plan_note("A").name]

    regular = (await harness.client.get(f"/api/notes/{regular_id}/day", headers=practice.admin)).json()
    audit = (await harness.client.get(f"/api/notes/{audited}/day", headers=practice.admin)).json()

    assert [note["id"] for note in regular["notes"]] == [regular_id]
    assert [note["id"] for note in audit["notes"]] == [audited]
    assert (regular["total_minutes"], regular["duplicates"]) == (35, [])


async def test_hq_waiting_and_query_figures_count_regular_work_only(harness):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    assert (
        await upload_into(harness, practice, project, {file_for(1): BILLED, file_for(2): BILLED})
    ).status_code == 200
    assert (await upload_note(harness, practice)).status_code == 200

    rows = (await harness.client.get("/api/hq/practices", headers=await hq_headers(harness))).json()
    metrics = (await harness.client.get("/api/insights/queries", headers=practice.admin)).json()

    assert next(row for row in rows if row["id"] == practice.id)["waiting"] == 1
    assert metrics["total"]["notes"] == 1


async def _templates(practice_id: str) -> int:
    async with SessionFactory() as db:
        found = select(func.count(PassageCluster.id)).where(
            PassageCluster.practice_id == practice_id, PassageCluster.template.is_(True)
        )
        return await db.scalar(found) or 0


async def test_a_passage_becomes_a_template_only_when_three_providers_of_one_scope_share_it(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    others = [await add_provider(harness, practice, name=name, specialty=None) for name in ("Omar Haddad", "Lena Park")]
    for provider, marker in zip(others, "AB", strict=True):
        await upload_batch(harness, practice, provider, VISITS[marker][0], [_plan_note(marker)])
    await upload_batch(harness, practice, practice.provider_id, VISITS["C"][0], [_plan_note("C")], project_id=project)
    await _read(harness, icd_catalog, 3)

    assert await _templates(practice.id) == 0
    await upload_batch(harness, practice, practice.provider_id, VISITS["D"][0], [_plan_note("D")])
    await _read(harness, icd_catalog, 1)
    assert await _templates(practice.id) >= 1
