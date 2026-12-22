import pytest
from sqlalchemy import select

from app.ai.contracts import MeatElements
from app.core.db import SessionFactory
from app.models import CodeSet, Note
from app.services import auto_approval
from app.services import findings as finding_builder
from app.services.auto_approval import auto_approve, auto_approve_eligible
from tests.api.quality_helpers import matching_report, read_note, seed_audit, user_id, verified_matching_report
from tests.api.review_helpers import approve
from tests.api.round_helpers import approve_together
from tests.builders import practice_with_provider

ADMIN_EMAIL = "admin@lakeside.example.com"
CPT_ONLY = "99215"
MATCHING = "99215, I10, E11.9, N18.30"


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


async def test_a_note_with_a_diagnosis_bodha_adds_waits_for_a_person(harness, icd_catalog, monkeypatch):
    practice = await practice_with_provider(harness)
    note_id = await read_note(harness, practice, icd_catalog, 1, verified_matching_report(), billed=CPT_ONLY)
    await _eligible_provider(harness, practice, note_id, monkeypatch)

    assert await _placed(note_id) == ("approve", "matches", False)


async def test_a_billed_claim_with_verified_diagnoses_is_approved_automatically(harness, icd_catalog, monkeypatch):
    practice = await practice_with_provider(harness)
    note_id = await read_note(harness, practice, icd_catalog, 1, verified_matching_report())
    await _eligible_provider(harness, practice, note_id, monkeypatch)

    assert await _placed(note_id) == ("approve", "matches", True)
    async with SessionFactory() as db:
        await auto_approve(db, await db.get_one(Note, note_id))
        await db.commit()
    async with SessionFactory() as db:
        final = await db.scalar(select(CodeSet).where(CodeSet.note_id == note_id, CodeSet.kind == "final"))
    assert [code["code"] for code in final.codes] == ["99215", "I10", "E11.9", "N18.30"]


async def test_a_billed_diagnosis_whose_evidence_is_not_in_the_note_waits_for_a_person(
    harness, icd_catalog, monkeypatch
):
    report = verified_matching_report()
    [first, *others] = report.diagnoses or []
    unproven = first.model_copy(update={"meat_elements": MeatElements()})
    report = report.model_copy(update={"diagnoses": [unproven, *others]})
    practice = await practice_with_provider(harness)
    note_id = await read_note(harness, practice, icd_catalog, 1, report)
    await _eligible_provider(harness, practice, note_id, monkeypatch)

    assert await _placed(note_id) == ("approve", "matches", False)


@pytest.mark.parametrize("billed", [f"{MATCHING}, 20610", f"{MATCHING}, 11720, 11721", f"{MATCHING}, 99215-25"])
async def test_a_claim_with_an_edit_or_two_visits_is_approved_only_by_a_person_who_opens_it(
    harness, icd_catalog, monkeypatch, billed
):
    practice = await practice_with_provider(harness)
    note_id = await read_note(harness, practice, icd_catalog, 1, verified_matching_report(), billed=billed)
    await _eligible_provider(harness, practice, note_id, monkeypatch)

    assert await _placed(note_id) == ("approve", "matches", False)
    async with SessionFactory() as db:
        assert (await db.get_one(Note, note_id)).sampleable is False
    assert await approve_together(harness, practice, [note_id]) == []
    assert (await approve(harness, practice, note_id)).json() == {"status": "approved"}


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
