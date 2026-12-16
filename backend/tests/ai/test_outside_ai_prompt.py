from app.ai.audit import AuditChecklistOutput, stamp_audit_ids
from app.ai.outside_ai import OutsideAiTool
from app.ai.prompts.audit import AUDIT_TASK
from app.ai.prompts.outside_ai import OUTSIDE_AI_TASK
from app.ai.schema import gemini_schema

AUDIT = {
    "requiredElements": [],
    "codingCompliance": [],
    "cmsCDICompliance": [],
    "riskAreas": [],
    "overallComplianceScore": 92,
    "auditSummary": "This progress note demonstrates good compliance.",
}
SIGN = {"drafted": True, "quote": "Certainly! Here is a progress note for this visit:"}


def test_an_audit_answer_without_the_outside_ai_field_says_not_drafted():
    audit = AuditChecklistOutput.model_validate(AUDIT)

    assert audit.outsideAiTool == OutsideAiTool(drafted=False, quote="")


def test_an_audit_answer_carries_the_outside_ai_judgment_through_its_ids():
    audit = stamp_audit_ids(AuditChecklistOutput.model_validate({**AUDIT, "outsideAiTool": SIGN}))

    assert audit.outsideAiTool == OutsideAiTool(**SIGN)
    assert audit.model_dump()["outsideAiTool"] == SIGN


def test_the_audit_task_asks_for_the_outside_ai_judgment_in_its_own_closing_section():
    assert AUDIT_TASK.endswith(OUTSIDE_AI_TASK)
    assert "# 8. OUTSIDE AI TOOL" in OUTSIDE_AI_TASK
    assert "outsideAiTool" in OUTSIDE_AI_TASK


def test_the_audit_schema_offers_the_outside_ai_field_without_requiring_it():
    schema = gemini_schema(AuditChecklistOutput)

    assert "outsideAiTool" in schema["properties"]
    assert "outsideAiTool" not in schema.get("required", [])
