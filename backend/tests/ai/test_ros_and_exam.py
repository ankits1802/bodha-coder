from __future__ import annotations

from app.ai.audit import AuditChecklistOutput, AuditWithRuleChecks
from app.ai.outside_ai import OutsideAiTool
from app.ai.prompts.audit import AUDIT_TASK
from app.ai.prompts.audit_elements import REQUIRED_ELEMENTS
from app.ai.prompts.ros_and_exam import ROS_AND_EXAM
from app.ai.review import PROMPT_VERSION
from app.codes.organ_systems import ORGAN_SYSTEMS

STORED = {
    "requiredElements": [],
    "codingCompliance": [],
    "cmsCDICompliance": [],
    "riskAreas": [],
    "overallComplianceScore": 90,
    "auditSummary": "Good.",
}


def test_the_audit_task_asks_for_the_review_of_systems_and_exam_after_the_required_elements():
    asked = AUDIT_TASK.index(ROS_AND_EXAM)

    assert AUDIT_TASK.count(ROS_AND_EXAM) == 1
    assert AUDIT_TASK.index(REQUIRED_ELEMENTS) < asked < AUDIT_TASK.index("# 2. CODING COMPLIANCE")
    assert all(system in ROS_AND_EXAM for system in ORGAN_SYSTEMS)
    assert "auditSummary, reviewOfSystems, examination and outsideAiTool." in AUDIT_TASK
    assert PROMPT_VERSION == "2026.12.7"


def test_the_answer_format_names_the_systems_from_the_catalogue_only():
    found = AuditChecklistOutput.model_json_schema()["$defs"]

    assert set(found["ReviewOfSystems"]["properties"]) == {"systems", "bySystem", "minimal"}
    assert set(found["Examination"]["properties"]) == {"systems", "bySystem", "vitalsOnly"}
    assert found["Examination"]["properties"]["systems"]["items"]["enum"] == list(ORGAN_SYSTEMS)


def test_systems_come_back_once_each_in_catalogue_order_and_unknown_names_are_dropped():
    audit = AuditChecklistOutput.model_validate(
        {
            **STORED,
            "reviewOfSystems": {"systems": ["Respiratory", "cardiovascular", "respiratory", "spleen", 3]},
            "examination": {"systems": ["skin"], "bySystem": True, "vitalsOnly": False},
        }
    )

    assert audit.reviewOfSystems is not None and audit.examination is not None
    assert audit.reviewOfSystems.systems == ["cardiovascular", "respiratory"]
    assert (audit.reviewOfSystems.bySystem, audit.reviewOfSystems.minimal) == (None, None)
    assert (audit.examination.systems, audit.examination.bySystem) == (["skin"], True)


def test_an_audit_read_before_the_fields_existed_still_loads_without_them():
    audit = AuditChecklistOutput.model_validate(STORED)

    assert (audit.reviewOfSystems, audit.examination) == (None, None)


def test_a_missing_or_garbled_review_exam_or_outside_tool_answer_reads_as_not_known_and_keeps_the_audit():
    audit = AuditChecklistOutput.model_validate(
        {
            **STORED,
            "reviewOfSystems": "negative",
            "examination": ["lungs clear"],
            "outsideAiTool": None,
        }
    )
    garbled = AuditChecklistOutput.model_validate(
        {
            **STORED,
            "reviewOfSystems": {"systems": "respiratory", "bySystem": "sometimes", "minimal": "yes"},
            "examination": {"systems": None, "vitalsOnly": [True]},
            "outsideAiTool": {"drafted": "perhaps", "quote": 7},
        }
    )

    assert (audit.reviewOfSystems, audit.examination, audit.outsideAiTool) == (None, None, OutsideAiTool())
    assert garbled.reviewOfSystems is not None and garbled.examination is not None
    assert (garbled.reviewOfSystems.systems, garbled.reviewOfSystems.bySystem, garbled.reviewOfSystems.minimal) == (
        [],
        None,
        True,
    )
    assert (garbled.examination.systems, garbled.examination.bySystem, garbled.examination.vitalsOnly) == (
        [],
        None,
        None,
    )
    assert garbled.outsideAiTool == OutsideAiTool(drafted=False, quote="")


def test_a_rule_answer_outside_the_answers_is_dropped_and_the_others_are_kept():
    audit = AuditWithRuleChecks.model_validate(
        {
            **STORED,
            "ruleChecks": [
                {"ruleId": "rule-ros", "answer": "probably", "quote": "ROS: negative"},
                {"ruleId": " rule-exam ", "answer": "Met", "quote": None},
                "rule-plan flagged",
                {"ruleId": "rule-plan", "answer": "flagged", "quote": "Plan: rest"},
            ],
        }
    )
    unlisted = AuditWithRuleChecks.model_validate({**STORED, "ruleChecks": None})

    assert [(check.ruleId, check.answer, check.quote) for check in audit.ruleChecks] == [
        ("rule-exam", "met", ""),
        ("rule-plan", "flagged", "Plan: rest"),
    ]
    assert unlisted.ruleChecks == []
