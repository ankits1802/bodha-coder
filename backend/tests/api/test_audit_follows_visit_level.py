import json
import re

from app.ai.audit import AuditChecklistOutput, CodingComplianceCheck, RiskArea
from tests.api.review_helpers import note_detail
from tests.builders import marisol_report, reviewed_note

BANNED = re.compile(r"upcod|downcod", re.I)


def _report():
    audit = AuditChecklistOutput(
        requiredElements=[],
        codingCompliance=[
            CodingComplianceCheck(check="E/M level support", status="Pass", finding="MDM supports 99215.")
        ],
        cmsCDICompliance=[],
        riskAreas=[RiskArea(id="risk-level", risk="Upcoding of the E/M level", severity="High", recommendation="")],
        overallComplianceScore=88,
        auditSummary="MDM only supports 99215. Upcoding is a risk. The note is signed.",
    )
    return marisol_report().model_copy(update={"audit": audit})


async def test_the_audit_on_the_note_agrees_with_bodhas_visit_level_and_never_says_upcoding(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog, _report())

    detail = await note_detail(harness, practice, note_id)

    visit = next(item for item in detail["findings"] if item["kind"] == "em")
    assert (visit["action"], visit["code_before"], visit["code_after"]) == ("lower", "99215", "99214")
    audit = detail["analysis"]["audit"]
    assert audit["auditSummary"] == "Billing higher is a risk. The note is signed."
    assert audit["codingCompliance"][0]["status"] == "Fail"
    assert audit["codingCompliance"][0]["finding"].startswith("Billed higher: 99215 is billed. Documentation supports")
    risks = [item for item in detail["findings"] if item["kind"] == "audit_risk"]
    assert [item["title"] for item in risks] == ["Billing higher of the E/M level"]
    assert not BANNED.search(json.dumps([audit, risks]))
