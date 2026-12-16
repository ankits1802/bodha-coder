from app.ai.audit import AuditChecklistOutput, stamp_audit_ids
from app.ai.outside_ai import OutsideAiTool
from app.ai.prompts.audit import AUDIT_TASK
from app.ai.prompts.outside_ai import OUTSIDE_AI_TASK
from app.ai.review import PROMPT_VERSION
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


def test_the_audit_task_asks_for_the_outside_ai_judgment_as_its_eighth_section_and_returns_it():
    asked = AUDIT_TASK.index(OUTSIDE_AI_TASK)

    assert AUDIT_TASK.count(OUTSIDE_AI_TASK) == 1
    assert AUDIT_TASK.index("# 7. ACTIONABLE FINDINGS") < asked < AUDIT_TASK.index("# WORDS AND LEVELS")
    assert asked < AUDIT_TASK.index("# OUTPUT")
    assert "# 8. OUTSIDE AI TOOL" in OUTSIDE_AI_TASK
    assert "auditSummary, reviewOfSystems, examination and outsideAiTool." in AUDIT_TASK
    assert PROMPT_VERSION == "2026.12.6"


def test_the_audit_schema_offers_the_outside_ai_field_without_requiring_it():
    schema = gemini_schema(AuditChecklistOutput)

    assert "outsideAiTool" in schema["properties"]
    assert "outsideAiTool" not in schema.get("required", [])
