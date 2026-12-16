from sqlalchemy import select

from app.core.db import SessionFactory
from app.models import CodeSet, Note
from app.services import auto_approval
from app.services import findings as finding_builder
from app.services.auto_approval import auto_approve, auto_approve_eligible
from tests.api.quality_helpers import matching_report, read_note, seed_audit, user_id, verified_matching_report
from tests.builders import practice_with_provider

ADMIN_EMAIL = "admin@lakeside.example.com"
CPT_ONLY = "99215"


async def _eligible_provider(harness, practice, note_id: str, monkeypatch) -> None:
    await seed_audit(note_id, await user_id(ADMIN_EMAIL), ["match"] * 35)
    switched = await harness.client.put(
        f"/api/quality/providers/{practice.provider_id}/auto-approve", headers=practice.admin, json={"on": True}
    )
    assert switched.status_code == 200, switched.text
    monkeypatch.setattr(auto_approval, "held_for_quality_check", lambda note_id: False)


async def _placed(note_id: str) -> tuple[str | None, str | None, bool]:
    async with SessionFactory() as db:
        note = await db.get_one(Note, note_id)
        return note.lane, note.lane_reason, await auto_approve_eligible(db, note)


async def test_diagnoses_added_with_verified_evidence_are_approved_automatically(harness, icd_catalog, monkeypatch):
    practice = await practice_with_provider(harness)
    note_id = await read_note(harness, practice, icd_catalog, 1, verified_matching_report(), billed=CPT_ONLY)
    await _eligible_provider(harness, practice, note_id, monkeypatch)

    assert await _placed(note_id) == ("approve", "matches", True)
    async with SessionFactory() as db:
        await auto_approve(db, await db.get_one(Note, note_id))
        await db.commit()
    async with SessionFactory() as db:
        final = await db.scalar(select(CodeSet).where(CodeSet.note_id == note_id, CodeSet.kind == "final"))
    assert [code["code"] for code in final.codes] == ["99215", "I10", "E11.9", "N18.30"]


async def test_diagnoses_without_verified_evidence_are_questions_and_never_billed_automatically(
    harness, icd_catalog, monkeypatch
):
    practice = await practice_with_provider(harness)
    note_id = await read_note(harness, practice, icd_catalog, 1, matching_report(), billed=CPT_ONLY)
    await _eligible_provider(harness, practice, note_id, monkeypatch)

    assert await _placed(note_id) == ("provider", "questions", False)


async def test_an_added_diagnosis_stored_without_verified_evidence_holds_the_note_for_a_person(
    harness, icd_catalog, monkeypatch
):
    practice = await practice_with_provider(harness)
    with monkeypatch.context() as earlier_rules:
        earlier_rules.setattr(finding_builder, "has_verified_meat", lambda detail: True)
        note_id = await read_note(harness, practice, icd_catalog, 1, matching_report(), billed=CPT_ONLY)
    await _eligible_provider(harness, practice, note_id, monkeypatch)

    assert await _placed(note_id) == ("approve", "matches", False)
