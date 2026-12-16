from sqlalchemy import update

from app.ai.contracts import DiagnosisFinding, ReviewReport
from app.core.db import SessionFactory
from app.models import Note
from app.services.approval import UNCONFIRMED_REFUSAL
from tests.api.review_helpers import approve, decide, note_detail
from tests.builders import DOCUMENTED, reviewed_note
from tests.em_reports import em_at

IMMUNIZATION = DiagnosisFinding(name="Encounter for immunization", icd10="Z23", status="supported", evidence=["flu"])
HYPERTENSION = DiagnosisFinding(name="Hypertension", icd10="I10", status="supported", evidence=["Hypertension"])


async def _bill(harness, practice, note_id: str, codes: str) -> None:
    edited = await harness.client.put(
        f"/api/notes/{note_id}/billed-codes", headers=practice.admin, json={"codes": codes, "reason": DOCUMENTED}
    )
    assert edited.status_code == 200, edited.text


async def _medicare(harness, practice, note_id: str) -> None:
    payer = await harness.client.post(
        "/api/practice/payers",
        headers=practice.admin,
        json={"name": "Medicare Part B", "payer_id": "MCRB", "plan_type": "medicare"},
    )
    assert payer.status_code == 200, payer.text
    async with SessionFactory() as db:
        await db.execute(update(Note).where(Note.id == note_id).values(payer=payer.json()["id"]))
        await db.commit()


async def test_a_medicare_flu_shot_visit_with_g2211_is_approved_with_every_line(harness, icd_catalog):
    report = ReviewReport(em=em_at("99214", "Moderate"), diagnoses=[IMMUNIZATION])
    practice, note_id = await reviewed_note(harness, icd_catalog, report)
    await _bill(harness, practice, note_id, "99214-25, G2211, G0008, 90686, Z23")
    await _medicare(harness, practice, note_id)

    checks = await harness.client.get(f"/api/notes/{note_id}/claim-checks", headers=practice.admin)
    assert checks.status_code == 200, checks.text
    assert checks.json()["payer_flags"] == []
    approved = await approve(harness, practice, note_id)
    assert approved.status_code == 200, approved.text

    exported = await harness.client.post("/api/billing/claim-lines", headers=practice.admin, json={"format": "json"})
    assert exported.status_code == 200, exported.text
    [claim] = exported.json()["claims"]
    assert [line["procedure"] for line in claim["lines"]] == ["99214", "G2211", "G0008", "90686"]
    assert claim["diagnoses"] == [{"pointer": "A", "code": "Z23"}]


async def test_a_code_in_no_cms_set_holds_approval_until_it_is_kept_with_a_reason(harness, icd_catalog):
    report = ReviewReport(em=em_at("99214", "Moderate"), diagnoses=[HYPERTENSION])
    practice, note_id = await reviewed_note(harness, icd_catalog, report)
    await _bill(harness, practice, note_id, "99214, 99999, I10")

    refused = await approve(harness, practice, note_id)
    assert (refused.status_code, refused.json()["message"]) == (409, UNCONFIRMED_REFUSAL)

    kept = await decide(
        harness, practice, note_id, {"choices": {"cpt:99999": "keep"}, "reasons": {"cpt:99999": DOCUMENTED}}
    )
    assert kept.status_code == 200, kept.text
    findings = (await note_detail(harness, practice, note_id))["findings"]
    item = next(item for item in findings if item["key"] == "cpt:99999")
    assert (item["choice"], item["override"]) == ("keep", DOCUMENTED)
    approved = await approve(harness, practice, note_id)
    assert approved.status_code == 200, approved.text
