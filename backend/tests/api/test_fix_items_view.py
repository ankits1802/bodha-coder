import json
import re

from app.ai.audit import AuditChecklistOutput, AuditFinding, RequiredElement, RiskArea
from tests.api.review_helpers import note_detail, provider_requests, provider_session
from tests.builders import marisol_report, reviewed_note

UNADDRESSED = "A prescribed medication is not addressed in the plan"
UNSIGNED = "Not found in the note: Provider signature."
RISK_LABEL = "Exam cloned from the last visit"
CODE = re.compile(r"\b(?:\d{4}[0-9FTU]|[A-TV-Z]\d[0-9AB](?:\.[0-9A-TV-Z]{1,4})?)\b")


def _report():
    audit = AuditChecklistOutput(
        requiredElements=[RequiredElement(element="Provider signature", present=False)],
        codingCompliance=[],
        cmsCDICompliance=[],
        riskAreas=[RiskArea(id="risk-cloned", risk=RISK_LABEL, severity="High")],
        overallComplianceScore=70,
        auditSummary="Unsigned.",
        findings=[
            AuditFinding(title=UNADDRESSED, detail="Metformin is listed and not addressed.", severity="High"),
            AuditFinding(title="E11.65 is billed without a plan", detail="Coded."),
            AuditFinding(title="Documentation does not support a high-level visit", detail="Level."),
            AuditFinding(title="Upcoding pattern in the plan", detail="Pattern."),
        ],
    )
    return marisol_report().model_copy(update={"audit": audit})


async def _ask(harness, practice, note_id: str, written: list[str]):
    body = {"questions": [], "written": written, "channel": "email"}
    return await harness.client.post(f"/api/notes/{note_id}/ask", headers=practice.admin, json=body)


async def test_the_note_lists_what_the_provider_could_fix_without_labels_codes_and_marks_what_was_asked(
    harness, icd_catalog
):
    practice, note_id = await reviewed_note(harness, icd_catalog, _report())

    fixes = (await note_detail(harness, practice, note_id))["fixes"]

    assert [(item["group"], item["text"], item["asked"]) for item in fixes] == [
        ("finding", UNADDRESSED, False),
        ("missing", UNSIGNED, False),
    ]
    assert fixes[0]["finding_key"] and fixes[1]["finding_key"] is None
    sent = await _ask(harness, practice, note_id, [fixes[0]["text"]])
    assert sent.status_code == 200, sent.text
    after = (await note_detail(harness, practice, note_id))["fixes"]
    assert [(item["text"], item["asked"]) for item in after] == [(UNADDRESSED, True), (UNSIGNED, False)]


async def test_the_provider_reads_each_item_sent_and_nothing_a_coder_keeps_to_themselves(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog, _report())
    fixes = (await note_detail(harness, practice, note_id))["fixes"]
    assert (await _ask(harness, practice, note_id, [item["text"] for item in fixes])).status_code == 200

    provider = await provider_session(harness, harness.messenger.last_fragment())
    [request] = await provider_requests(harness, provider)

    assert [(line["text"], line["element"]) for line in request["fixes"]] == [(UNADDRESSED, None), (UNSIGNED, None)]
    shown = json.dumps(request["fixes"])
    assert not CODE.search(shown)
    forbidden = (RISK_LABEL, "High", "Critical", "$", "Metformin is listed", "high-level", "Upcoding", "billed")
    assert not any(word in shown for word in forbidden)
