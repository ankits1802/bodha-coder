from __future__ import annotations

from app.ai.contracts import MeatElements, ReviewReport
from tests.api.review_helpers import note_detail
from tests.builders import DOCUMENTED, marisol_report, reviewed_note

CKD_ELEMENTS = {
    "monitor": {"present": False, "quote": "", "state": "no"},
    "evaluate": {"present": True, "quote": "eGFR 38", "state": "met"},
    "assess": {"present": True, "quote": "CKD, stable", "state": "met"},
    "treat": {"present": True, "quote": "start lisinopril", "state": "not_found"},
}
STORED = {
    "monitor": {"state": "no", "quote": ""},
    "evaluate": {"state": "met", "quote": "eGFR 38"},
    "assess": {"state": "met", "quote": "CKD, stable"},
    "treat": {"state": "not_found", "quote": "start lisinopril"},
}


def _with_ckd_elements() -> ReviewReport:
    report = marisol_report()
    elements = {"N18.30": MeatElements.model_validate(CKD_ELEMENTS), "I12.9": None}
    diagnoses = [
        item.model_copy(update={"meat_elements": elements[item.icd10]}) if item.icd10 in elements else item
        for item in report.diagnoses or []
    ]
    return report.model_copy(update={"diagnoses": diagnoses})


def _diagnosis_details(detail: dict) -> dict[str, dict]:
    return {item["key"]: item["detail"] for item in detail["findings"] if item["kind"] == "diagnosis"}


async def test_the_note_view_sends_each_checked_element_and_none_for_a_diagnosis_read_without_them(
    harness, icd_catalog
):
    practice, note_id = await reviewed_note(harness, icd_catalog, _with_ckd_elements())

    details = _diagnosis_details(await note_detail(harness, practice, note_id))

    assert details["dx:N18.30"]["meat_elements"] == STORED
    assert details["dx:N18.30"]["status"] == "needs_specificity"
    assert "meat_elements" not in details["dx:I12.9"]


async def test_a_billed_code_edit_keeps_the_elements_the_stored_reading_checked(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog, _with_ckd_elements())

    edited = await harness.client.put(
        f"/api/notes/{note_id}/billed-codes",
        headers=practice.admin,
        json={"codes": "99215, N18.30, E11.9", "reason": DOCUMENTED},
    )
    assert edited.status_code == 200, edited.text

    details = _diagnosis_details(await note_detail(harness, practice, note_id))
    assert details["dx:N18.30"]["meat_elements"] == STORED
