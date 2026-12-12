from types import SimpleNamespace

import pytest
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import DBAPIError

from app.core.db import SessionFactory
from app.core.errors import Conflict
from app.models import ApprovedClaim, ClaimExportItem, CodeSet, Note, Provider, utcnow
from app.services import auto_approval
from app.services.audit_guard import AUDIT_NOTE_REFUSAL
from app.services.claim_exports import approved_unexported
from app.services.claim_snapshots import Approver, write_snapshot
from tests.api.audit_helpers import project_id, read_audit_note, stored_note
from tests.api.claim_helpers import approved_note
from tests.api.quality_helpers import matching_report
from tests.api.request_rows import add_request
from tests.builders import practice_with_provider


async def _audit_note(harness, icd_catalog, report=None):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    return practice, await read_audit_note(harness, practice, icd_catalog, project, 1, report=report)


async def _snapshots() -> int:
    async with SessionFactory() as db:
        return await db.scalar(select(func.count(ApprovedClaim.id))) or 0


async def test_an_audit_note_is_read_into_no_lane_never_sampled_and_kept_out_of_the_queue(harness, icd_catalog):
    practice, note_id = await _audit_note(harness, icd_catalog)

    note = await stored_note(note_id)
    queue = (await harness.client.get("/api/notes", headers=practice.admin)).json()

    assert (note.status, note.lane, note.lane_reason, note.sampleable) == ("ready", None, None, False)
    assert (note.level_group, note.headline) == ("billed_higher", "Billed too high")
    assert queue["items"] == [] and queue["all_total"] == 0
    assert all(counts["total"] == 0 for counts in queue["groups"].values())


async def test_approving_an_audit_note_one_by_one_or_in_bulk_is_refused(harness, icd_catalog):
    practice, note_id = await _audit_note(harness, icd_catalog, matching_report())

    one = await harness.client.post(f"/api/notes/{note_id}/approve", headers=practice.admin)
    many = await harness.client.post("/api/notes/approve", headers=practice.admin, json={"note_ids": [note_id]})

    assert (one.status_code, one.json()["message"]) == (409, AUDIT_NOTE_REFUSAL)
    assert many.json() == {"approved": []}
    assert (await stored_note(note_id)).status == "ready"
    assert await _snapshots() == 0


async def test_a_compliance_decision_on_an_audit_note_is_refused(harness, icd_catalog):
    practice, note_id = await _audit_note(harness, icd_catalog)
    async with SessionFactory() as db:
        await db.execute(update(Note).where(Note.id == note_id).values(lane="compliance", lane_reason="audit_risk"))
        await db.commit()

    confirmed = await harness.client.post(
        f"/api/notes/{note_id}/compliance", headers=practice.admin, json={"decision": "confirm"}
    )

    assert (confirmed.status_code, confirmed.json()["message"]) == (409, AUDIT_NOTE_REFUSAL)
    assert await _snapshots() == 0


async def test_auto_approval_passes_over_an_audit_note_it_would_otherwise_take(harness, icd_catalog, monkeypatch):
    practice, note_id = await _audit_note(harness, icd_catalog, matching_report())

    async def eligible(db, provider):
        return SimpleNamespace(eligible=True)

    monkeypatch.setattr(auto_approval, "provider_eligibility", eligible)
    monkeypatch.setattr(auto_approval, "held_for_quality_check", lambda note_id: False)
    async with SessionFactory() as db:
        await db.execute(update(Provider).values(auto_approve=True))
        await db.execute(update(Note).where(Note.id == note_id).values(lane="approve", lane_reason="matches"))
        await db.commit()
    async with SessionFactory() as db:
        note = await db.get_one(Note, note_id)
        assert await auto_approval.auto_approve_eligible(db, note) is False
        note.project_id = None
        assert await auto_approval.auto_approve_eligible(db, note) is True
        await db.rollback()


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
    assert await _snapshots() == 1
