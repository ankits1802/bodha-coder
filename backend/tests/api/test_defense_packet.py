from __future__ import annotations

import io
import re

from pypdf import PdfReader

from app.ai.contracts import MeatElements
from tests.api.review_helpers import provider_requests, sign_answers
from tests.builders import marisol_report, practice_with_provider, read_next_note, reviewed_note

QUESTION = "What stage is the kidney disease?"
SIGNED_ADDENDUM = re.compile(
    r"Addendum \(amendment to the original note\) · signed \d{2} [A-Z][a-z]{2} \d{4} \d{2}:\d{2}"
)


async def _signed_addendum(harness, practice, note_id, icd_catalog) -> None:
    asked = await harness.client.post(
        f"/api/notes/{note_id}/ask",
        headers=practice.admin,
        json={"questions": [{"key": "dx:N18.30", "text": QUESTION}], "channel": "email", "hold": True},
    )
    assert asked.status_code == 200, asked.text
    token = harness.messenger.last_fragment()
    await harness.client.post("/api/respond/code", json={"token": token})
    verified = await harness.client.post(
        "/api/respond/verify", json={"token": token, "code": harness.messenger.last_code()}
    )
    provider = {"Authorization": f"Bearer {verified.json()['provider_token']}"}
    [request] = await provider_requests(harness, provider)
    answered = await sign_answers(harness, provider, request["id"], [{"key": "dx:N18.30", "choice": "Yes"}])
    assert answered.status_code == 200, answered.text
    await read_next_note(harness, icd_catalog)


def _pages(content: bytes) -> list[str]:
    return [" ".join((page.extract_text() or "").split()) for page in PdfReader(io.BytesIO(content)).pages]


async def test_the_packet_defends_the_approved_claim_with_its_evidence_and_the_signed_addendum(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    await _signed_addendum(harness, practice, note_id, icd_catalog)
    approved = await harness.client.post(f"/api/notes/{note_id}/approve", headers=practice.admin)
    assert approved.json() == {"status": "approved"}, approved.text

    response = await harness.client.get(f"/api/notes/{note_id}/defense-packet", headers=practice.admin)

    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")
    file_name = f"bodha-defense-packet-20261125-{note_id[:8]}.pdf"
    assert response.headers["content-disposition"] == f'attachment; filename="{file_name}"'
    cover, *rest = _pages(response.content)
    inside = " ".join(rest)
    assert "Patient R.M." in cover and "Date of service 25 Nov 2026" in cover
    assert "Reyes" not in cover and "Marisol" not in cover
    assert "prompt version test" in cover
    assert "Patient Reyes Marisol" in inside
    assert "Final claim" in inside and "Billed codes" in inside
    assert "Visit level · 99215 → 99214 · Accepted by default" in inside
    assert "“increase metformin”" in inside
    assert "ICD-10-CM FY2027 release (CDC) for the date of service" in inside
    assert SIGNED_ADDENDUM.search(inside)
    assert "Late entry by Elena Varga, MD on " in inside
    assert "for the visit of 25 Nov 2026: CKD, stable: Yes." in inside


async def test_the_packet_names_the_meat_elements_found_in_the_note_with_their_quotes(harness, icd_catalog):
    elements = MeatElements.model_validate(
        {
            "evaluate": {"present": True, "quote": "BP 148/92", "state": "met"},
            "assess": {"present": True, "quote": "Hypertension above goal", "state": "met"},
            "treat": {"present": True, "quote": "stop lisinopril", "state": "not_found"},
        }
    )
    report = marisol_report()
    diagnoses = [
        item.model_copy(update={"meat_elements": elements}) if item.icd10 == "I12.9" else item
        for item in report.diagnoses or []
    ]
    practice, note_id = await reviewed_note(harness, icd_catalog, report.model_copy(update={"diagnoses": diagnoses}))

    response = await harness.client.get(f"/api/notes/{note_id}/defense-packet", headers=practice.admin)

    assert response.status_code == 200, response.text
    inside = " ".join(_pages(response.content)[1:])
    assert "MEAT in the note: Evaluate, Assess " in inside
    assert "Evaluate: “BP 148/92”" in inside and "Assess: “Hypertension above goal”" in inside
    assert "stop lisinopril" not in inside and "Treat: “" not in inside


async def test_the_packet_prints_as_quotes_only_words_the_note_holds(harness, icd_catalog):
    report = marisol_report()
    diagnoses = [
        item.model_copy(update={"evidence": ["Hypertension above goal", "creatinine rising since June"]})
        if item.icd10 == "I12.9"
        else item
        for item in report.diagnoses or []
    ]
    level = report.em.model_copy(update={"evidence": ["increase metformin", "forty minutes in total"]})
    changed = report.model_copy(update={"diagnoses": diagnoses, "em": level})
    practice, note_id = await reviewed_note(harness, icd_catalog, changed)

    response = await harness.client.get(f"/api/notes/{note_id}/defense-packet", headers=practice.admin)

    inside = " ".join(_pages(response.content)[1:])
    assert "“increase metformin”" in inside and "“Hypertension above goal”" in inside
    assert "creatinine rising" not in inside and "forty minutes" not in inside


async def test_downloading_the_packet_is_written_to_the_access_log(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)

    response = await harness.client.get(f"/api/notes/{note_id}/defense-packet", headers=practice.admin)

    assert response.status_code == 200, response.text
    assert "Claim as decided, not approved" in " ".join(_pages(response.content))
    log = (await harness.client.get("/api/access-log", headers=practice.admin)).json()["items"]
    assert any(row["action"] == "downloaded defense packet" for row in log)


async def test_another_practice_cannot_download_the_packet(harness, icd_catalog):
    _, note_id = await reviewed_note(harness, icd_catalog)
    other = await practice_with_provider(harness, name="Hillcrest", admin_email="admin@hillcrest.example.com")

    response = await harness.client.get(f"/api/notes/{note_id}/defense-packet", headers=other.admin)

    assert response.status_code == 404
