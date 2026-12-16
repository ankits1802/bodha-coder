from __future__ import annotations

import json
from dataclasses import replace

import pytest

from app.ai.audit import AuditChecklistOutput, AuditWithRuleChecks, RuleCheck
from app.ai.bundle import bundle_schema
from app.ai.contracts import ReviewReport, RuleQuestion
from app.ai.errors import ModelRefused
from app.ai.prompts.audit import AUDIT_TASK, render_audit_task
from app.ai.prompts.rule_questions import RULES_HEADING, render_rule_questions
from app.ai.review import review_note
from app.ai.rule_questions import RuleCheckAnswer, ask_rule_checks, verified_rule_checks
from app.ai.schema import gemini_schema
from tests.ai.answers import METFORMIN_PLAN, NOTE, as_text, audit_answer, full_answer, review_inputs
from tests.fakes import FakeModelClient

ROS = RuleQuestion("rule-ros", "Is the review of systems just one line?")
EXAM = RuleQuestion("rule-exam", "Is the physical exam missing or not documented system by system?")
QUESTIONS = (ROS, EXAM)
UNHELD_QUOTE = "Review of systems negative in twelve systems."
PLAIN_OUTPUT = (
    "Return requiredElements, codingCompliance, cmsCDICompliance, riskAreas and findings arrays, "
    "overallComplianceScore,\nauditSummary, reviewOfSystems, examination and outsideAiTool.\n"
)
RULED_OUTPUT = (
    "Return requiredElements, codingCompliance, cmsCDICompliance, riskAreas, findings and ruleChecks arrays,\n"
    "overallComplianceScore, auditSummary, reviewOfSystems, examination and outsideAiTool.\n"
)


def _with_rules(*checks: dict[str, str]) -> str:
    return as_text(full_answer(audit={**audit_answer(), "ruleChecks": list(checks)}))


async def _sent(questions: tuple[RuleQuestion, ...], answer: str) -> tuple[FakeModelClient, ReviewReport]:
    client = FakeModelClient([answer])
    outcome = await review_note(client, replace(review_inputs(), rule_questions=questions))
    return client, outcome.report


def test_the_audit_task_without_rule_questions_is_the_audit_task_unchanged():
    assert render_audit_task(()) == AUDIT_TASK
    assert RULES_HEADING not in AUDIT_TASK
    assert render_rule_questions(()) == ""


async def test_a_note_without_project_rules_sends_the_same_prompt_and_format_less_the_rules_block():
    without, _ = await _sent((), as_text(full_answer()))
    asked, _ = await _sent(QUESTIONS, _with_rules())

    plain, ruled = without.calls[0], asked.calls[0]
    block = render_rule_questions(QUESTIONS)
    assert RULES_HEADING not in plain.prompt and "ruleChecks" not in json.dumps(plain.schema)
    assert ruled.prompt.count(block) == 1
    assert ruled.prompt.replace(block, "").replace(RULED_OUTPUT, PLAIN_OUTPUT) == plain.prompt
    assert ruled.prompt.index(block) < ruled.prompt.index("# 2. CODING COMPLIANCE")
    assert '"ruleId": "rule-ros"' in block and EXAM.question in block
    audit_format = ruled.schema["$defs"]["AuditWithRuleChecks"]
    plain_format = plain.schema["$defs"]["AuditChecklistOutput"]
    assert set(audit_format["properties"]) - set(plain_format["properties"]) == {"ruleChecks"}
    assert set(audit_format["required"]) - set(plain_format["required"]) == {"ruleChecks"}
    assert ruled.schema["$defs"]["RuleCheck"]["properties"]["answer"]["enum"] == ["flagged", "met", "not_applicable"]


def test_the_output_line_names_rule_checks_only_when_the_audit_asks_questions():
    assert AUDIT_TASK.endswith("# OUTPUT\n" + PLAIN_OUTPUT)
    assert "ruleChecks" not in AUDIT_TASK
    assert render_audit_task(QUESTIONS).endswith("# OUTPUT\n" + RULED_OUTPUT)


def test_a_rule_answer_format_requires_rule_checks_and_a_plain_audit_format_never_names_them():
    ruled = bundle_schema(["audit"], audit=AuditWithRuleChecks)
    plain = bundle_schema(["audit"])

    assert "ruleChecks" in ruled["$defs"]["AuditWithRuleChecks"]["required"]
    assert "ruleChecks" not in json.dumps(plain)
    assert gemini_schema(RuleCheckAnswer)["required"] == ["ruleChecks"]


async def test_rule_answers_keep_their_answer_and_drop_a_quote_the_note_does_not_hold():
    answer = _with_rules(
        {"ruleId": "rule-ros", "answer": "Flagged", "quote": METFORMIN_PLAN},
        {"ruleId": "rule-exam", "answer": "met", "quote": UNHELD_QUOTE},
        {"ruleId": "rule-unknown", "answer": "flagged", "quote": METFORMIN_PLAN},
        {"ruleId": "rule-ros", "answer": "met", "quote": ""},
    )

    _, report = await _sent(QUESTIONS, answer)

    assert report.audit is not None
    assert [(check.ruleId, check.answer, check.quote) for check in report.audit.ruleChecks] == [
        ("rule-ros", "flagged", METFORMIN_PLAN),
        ("rule-exam", "met", ""),
    ]


def test_an_answer_resting_on_absence_keeps_its_empty_quote():
    checks = [RuleCheck(ruleId="rule-exam", answer="flagged", quote="")]

    assert verified_rule_checks(checks, NOTE, QUESTIONS) == checks


def test_a_report_stored_before_rule_questions_reads_with_no_rule_answers():
    stored = json.loads(as_text(audit_answer()))

    assert AuditChecklistOutput.model_validate(stored).ruleChecks == []


async def test_a_focused_check_sends_the_note_and_the_questions_alone_and_verifies_quotes():
    reply = {"ruleChecks": [{"ruleId": "rule-ros", "answer": "met", "quote": UNHELD_QUOTE}]}
    client = FakeModelClient([json.dumps(reply)])

    outcome = await ask_rule_checks(client, replace(review_inputs(), rule_questions=QUESTIONS))

    [call] = client.calls
    assert call.requested_parts() == {"ruleChecks"}
    assert NOTE in call.prompt and render_rule_questions(QUESTIONS) in call.prompt
    assert "# 2. CODING COMPLIANCE" not in call.prompt
    assert [(check.ruleId, check.answer, check.quote) for check in outcome.checks] == [("rule-ros", "met", "")]
    assert [(reply.input_tokens, reply.output_tokens) for reply in outcome.replies] == [(100, 50)]
    assert len(outcome.prompt_sha256) == 64


async def test_an_unreadable_focused_answer_is_asked_once_more_and_the_second_answer_kept_with_both_calls():
    reply = {"ruleChecks": [{"ruleId": "rule-exam", "answer": "flagged", "quote": ""}]}
    client = FakeModelClient(["not json at all", json.dumps(reply)])

    outcome = await ask_rule_checks(client, replace(review_inputs(), rule_questions=QUESTIONS))

    assert [(check.ruleId, check.answer, check.quote) for check in outcome.checks] == [("rule-exam", "flagged", "")]
    assert [(reply.input_tokens, reply.output_tokens) for reply in outcome.replies] == [(100, 50), (100, 50)]
    assert [call.prompt for call in client.calls] == [client.calls[0].prompt] * 2


@pytest.mark.parametrize("answer", ["not json at all", "{}"])
async def test_a_focused_answer_unreadable_twice_is_refused_for_good_and_carries_both_calls(answer):
    client = FakeModelClient([answer, answer])

    with pytest.raises(ModelRefused) as raised:
        await ask_rule_checks(client, replace(review_inputs(), rule_questions=QUESTIONS))

    assert str(raised.value) == "The model's answer to the rule questions could not be read."
    assert [reply.model for reply in raised.value.spent] == ["fake-gemini", "fake-gemini"]
    assert len(client.calls) == 2


async def test_a_focused_check_needs_questions_and_the_note_text():
    with pytest.raises(ValueError):
        await ask_rule_checks(FakeModelClient([]), review_inputs())
    with pytest.raises(ValueError):
        await ask_rule_checks(FakeModelClient([]), replace(review_inputs(note_text=None), rule_questions=QUESTIONS))
