from types import SimpleNamespace

import pytest
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import DBAPIError

from app.core.db import SessionFactory
from app.core.errors import Conflict
from app.models import AddendumRequest, ApprovedClaim, ClaimExportItem, CodeSet, Note, Practice, Provider, utcnow
from app.models.quality import AuditVerdict
from app.services import auto_approval
from app.services.audit_verdicts import NOT_AN_AUDIT_NOTE, Verdict, record_verdict
from app.services.claim_exports import approved_unexported
from app.services.claim_snapshots import Approver, write_snapshot
from tests.api.audit_helpers import project_id, read_audit_note, stored_note
from tests.api.claim_helpers import approved_note
from tests.api.quality_helpers import matching_report
from tests.api.request_rows import add_request
from tests.api.return_helpers import matching_report_with_critical_risk
from tests.builders import DOCUMENTED, practice_with_provider


async def _audit_note(harness, icd_catalog, report=None):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    return practice, await read_audit_note(harness, practice, icd_catalog, project, 1, report=report)


async def _count(model) -> int:
    async with SessionFactory() as db:
        return await db.scalar(select(func.count(model.id))) or 0


async def _verdicts(note_id: str) -> list[AuditVerdict]:
    async with SessionFactory() as db:
        rows = await db.scalars(select(AuditVerdict).where(AuditVerdict.note_id == note_id))
        return list(rows.all())


async def _final_sets() -> int:
    async with SessionFactory() as db:
        return await db.scalar(select(func.count(CodeSet.id)).where(CodeSet.kind == "final")) or 0


async def _nothing_billed_or_sent() -> None:
    assert (await _count(ApprovedClaim), await _final_sets(), await _count(AddendumRequest)) == (0, 0, 0)


async def test_an_audit_note_is_placed_in_its_lane_and_group_and_stays_out_of_the_regular_queue(harness, icd_catalog):
    practice, note_id = await _audit_note(harness, icd_catalog)

    note = await stored_note(note_id)
    queue = (await harness.client.get("/api/notes", headers=practice.admin)).json()
    scoped = (await harness.client.get(f"/api/notes?project_id={note.project_id}", headers=practice.admin)).json()

    assert (note.status, note.lane, note.lane_reason, note.level_group) == (
        "ready",
        "coder",
        "code_changes",
        "billed_higher",
    )
    assert queue["items"] == [] and queue["all_total"] == 0 and queue["project"] is None
    assert all(counts["total"] == 0 for counts in queue["lanes"].values())
    assert [item["id"] for item in scoped["items"]] == [note_id]
    assert (scoped["lanes"]["coder"]["total"], scoped["groups"]["billed_higher"]["total"]) == (1, 1)
    assert scoped["project"]["id"] == note.project_id


async def test_approving_an_audit_note_records_an_audit_verdict_and_never_a_claim(harness, icd_catalog):
    practice, note_id = await _audit_note(harness, icd_catalog, matching_report())

    approved = await harness.client.post(f"/api/notes/{note_id}/approve", headers=practice.admin)

    assert (approved.status_code, approved.json()) == (200, {"status": "audited"})
    note = await stored_note(note_id)
    assert (note.lane, note.headline, note.approved_by, note.approved_at) == (None, "Audited", None, None)
    [verdict] = await _verdicts(note_id)
    assert (verdict.reason, verdict.visit_code, verdict.decider_role) == ("approved", "99215", "admin")
    assert (verdict.project_id, verdict.analysis_id) == (note.project_id, note.current_analysis_id)
    assert {code["code"] for code in verdict.codes} == {"99215", "I10", "E11.9", "N18.30"}
    await _nothing_billed_or_sent()
    detail = (await harness.client.get(f"/api/notes/{note_id}", headers=practice.admin)).json()
    assert detail["note"]["project"]["verdict"]["code"] == "99215"


async def test_approving_audit_notes_together_records_a_verdict_for_each(harness, icd_catalog):
    practice, note_id = await _audit_note(harness, icd_catalog, matching_report())

    together = await harness.client.post("/api/notes/approve", headers=practice.admin, json={"note_ids": [note_id]})

    assert together.json() == {"approved": [note_id]}
    assert [row.reason for row in await _verdicts(note_id)] == ["approved"]
    await _nothing_billed_or_sent()


async def test_confirming_a_lower_level_never_asks_the_provider_even_with_the_step_on(harness, icd_catalog):
    practice, note_id = await _audit_note(harness, icd_catalog)
    async with SessionFactory() as db:
        await db.execute(update(Practice).values(ask_lower_acceptance=True))
        await db.commit()

    approved = await harness.client.post(f"/api/notes/{note_id}/approve", headers=practice.admin)

    assert approved.status_code == 200, approved.text
    [verdict] = await _verdicts(note_id)
    assert verdict.visit_code == "99214"
    await _nothing_billed_or_sent()


async def test_a_kept_level_is_the_audited_level_with_its_reason(harness, icd_catalog):
    practice, note_id = await _audit_note(harness, icd_catalog)
    kept = {"choices": {"em": "keep"}, "reasons": {"em": DOCUMENTED}}
    assert (
        await harness.client.put(f"/api/notes/{note_id}/decisions", headers=practice.admin, json=kept)
    ).status_code == 200

    await harness.client.post(f"/api/notes/{note_id}/approve", headers=practice.admin)

    [verdict] = await _verdicts(note_id)
    assert verdict.visit_code == "99215"
    assert [(item["key"], item["choice"], item["override_reason"]) for item in verdict.decisions] == [
        ("em", "keep", "documentation")
    ]


@pytest.mark.parametrize(("decision", "reason"), [("confirm", None), ("keep", "The level is documented")])
async def test_compliance_confirm_and_keep_record_verdicts_on_an_audit_note(harness, icd_catalog, decision, reason):
    practice, note_id = await _audit_note(harness, icd_catalog, matching_report_with_critical_risk())
    assert (await stored_note(note_id)).lane == "compliance"

    body = {"decision": decision, "reason": reason} if reason else {"decision": decision}
    decided = await harness.client.post(f"/api/notes/{note_id}/compliance", headers=practice.admin, json=body)

    assert (decided.status_code, decided.json()["status"]) == (200, "audited")
    assert [row.reason for row in await _verdicts(note_id)] == [f"compliance {decision}"]
    await _nothing_billed_or_sent()


async def test_auto_approval_records_an_automatic_verdict_on_an_audit_note(harness, icd_catalog, monkeypatch):
    practice, note_id = await _audit_note(harness, icd_catalog, matching_report())

    async def eligible(db, provider):
        return SimpleNamespace(eligible=True)

    monkeypatch.setattr(auto_approval, "provider_eligibility", eligible)
    monkeypatch.setattr(auto_approval, "held_for_quality_check", lambda note_id: False)
    async with SessionFactory() as db:
        await db.execute(update(Provider).values(auto_approve=True))
        await db.commit()
    async with SessionFactory() as db:
        note = await db.get_one(Note, note_id)
        assert await auto_approval.auto_approve_eligible(db, note) is True
        await auto_approval.auto_approve(db, note)
        await db.commit()

    [verdict] = await _verdicts(note_id)
    assert (verdict.reason, verdict.decided_by, verdict.decider_name) == ("auto", None, "Bodha (auto)")
    assert (await stored_note(note_id)).status == "audited"
    await _nothing_billed_or_sent()


async def test_reopening_an_audited_note_puts_it_back_in_its_lane_and_keeps_the_verdict(harness, icd_catalog):
    practice, note_id = await _audit_note(harness, icd_catalog, matching_report())
    await harness.client.post(f"/api/notes/{note_id}/approve", headers=practice.admin)

    reopened = await harness.client.post(f"/api/notes/{note_id}/reopen", headers=practice.admin)

    assert (reopened.status_code, reopened.json()) == (200, {"status": "ready"})
    note = await stored_note(note_id)
    assert (note.lane, note.lane_reason) == ("approve", "matches")
    assert len(await _verdicts(note_id)) == 1
    detail = (await harness.client.get(f"/api/notes/{note_id}", headers=practice.admin)).json()
    assert detail["note"]["project"]["verdict"] is None


async def test_the_database_refuses_a_verdict_for_a_note_outside_the_named_project(harness, icd_catalog):
    practice, note_id = await approved_note(harness, icd_catalog)
    project = await project_id(harness, practice)
    async with SessionFactory() as db:
        with pytest.raises(DBAPIError, match="verdict belongs to a note of its bulk audit"):
            db.add(
                AuditVerdict(
                    practice_id=practice.id,
                    project_id=project,
                    note_id=note_id,
                    codes=[],
                    decisions=[],
                    reason="auto",
                    decided_by=None,
                    decider_name="Bodha (auto)",
                    decider_role="system",
                )
            )
            await db.flush()


async def test_the_verdict_writer_refuses_a_regular_note(harness, icd_catalog):
    practice, note_id = await approved_note(harness, icd_catalog)
    async with SessionFactory() as db:
        note = await db.get_one(Note, note_id)
        with pytest.raises(Conflict, match=NOT_AN_AUDIT_NOTE):
            await record_verdict(db, note, (), [], by=Approver(None, "x", "admin"), verdict=Verdict("approved"))


async def _attach(note_id: str, project: str | None) -> None:
    async with SessionFactory() as db:
        await db.execute(update(Note).where(Note.id == note_id).values(project_id=project))
        await db.commit()


async def _ready_to_bill(harness, practice) -> list[str]:
    async with SessionFactory() as db:
        exportable = [note.id for note, _ in (await db.execute(approved_unexported(practice.id))).all()]
    billing = await harness.client.get("/api/billing", headers=practice.admin)
    assert billing.status_code == 200
    return sorted({*exportable, *(item["id"] for item in billing.json()["items"])})


async def test_an_approved_claim_whose_note_joins_an_audit_is_never_billed_or_exported(harness, icd_catalog):
    practice, note_id = await approved_note(harness, icd_catalog)
    project = await project_id(harness, practice)
    assert await _ready_to_bill(harness, practice) == [note_id]

    await _attach(note_id, project)

    assert await _ready_to_bill(harness, practice) == []
    await _attach(note_id, None)
    assert await _ready_to_bill(harness, practice) == [note_id]


async def test_an_audited_note_is_never_ready_to_bill(harness, icd_catalog):
    practice, note_id = await _audit_note(harness, icd_catalog, matching_report())
    await harness.client.post(f"/api/notes/{note_id}/approve", headers=practice.admin)

    assert await _ready_to_bill(harness, practice) == []


def _copy(table, note_id: str):
    columns = [column.name for column in table.columns]
    fresh = {"id": "md5(random()::text)", "revision": "revision + 1"}
    values = ", ".join(fresh.get(column, column) for column in columns)
    return text(
        f"INSERT INTO {table.name} ({', '.join(columns)}) SELECT {values} FROM {table.name} WHERE note_id = :note"
    ).bindparams(note=note_id)


async def test_the_database_refuses_a_request_a_claim_snapshot_or_an_export_line_for_an_audit_note(
    harness, icd_catalog
):
    practice, note_id = await approved_note(harness, icd_catalog)
    exported = await harness.client.post("/api/billing/export", headers=practice.admin, json={})
    assert exported.status_code == 200, exported.text
    await _attach(note_id, await project_id(harness, practice))

    for table in (ApprovedClaim.__table__, ClaimExportItem.__table__):
        async with SessionFactory() as db:
            with pytest.raises(DBAPIError, match="bulk audit"):
                await db.execute(_copy(table, note_id))
    with pytest.raises(DBAPIError, match="bulk audit"):
        await add_request(note_id, keys=("dx:N18.30",), sent_at=utcnow())


async def test_the_approval_snapshot_writer_refuses_an_audit_note(harness, icd_catalog):
    practice, note_id = await approved_note(harness, icd_catalog)
    await _attach(note_id, await project_id(harness, practice))
    async with SessionFactory() as db:
        note = await db.get_one(Note, note_id)
        final = await db.scalar(
            select(CodeSet).where(CodeSet.note_id == note_id, CodeSet.kind == "final").order_by(CodeSet.revision.desc())
        )
        with pytest.raises(Conflict, match="bulk audit"):
            await write_snapshot(db, note, final, Approver(None, "Practice Admin", "admin"), [])
    assert await _count(ApprovedClaim) == 1
