from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

from app.adapters.demo_answers import DemoCodeBook
from app.adapters.demo_model import DemoModelClient
from app.adapters.demo_rule_answers import demo_rule_questions
from app.ai.contracts import BilledCode, ReviewInputs, RuleQuestion
from app.ai.prompts.rule_questions import render_rule_check_prompt
from app.ai.review import review_note
from app.ai.rule_questions import ask_rule_checks
from app.codes.em import em_ladder

NOTE = (
    "Chief complaint: cough for three days.\n"
    "ROS: negative.\n"
    "Exam: lungs clear to auscultation.\n"
    "Assessment and plan:\n"
    "1. Acute bronchitis. Rest and fluids.\n"
    "Electronically signed: Dr A K"
)
QUESTIONS = tuple(
    RuleQuestion(f"rule-{number}", question)
    for number, question in enumerate(
        (
            "Is the review of systems just one line?",
            "Is the physical exam missing or not documented system by system?",
            "Is the visit time missing?",
            "Is the chief complaint missing?",
            "Is the plan missing a follow-up?",
            "Is the note unsigned?",
        )
    )
)
FIRST_LINE = "Chief complaint: cough for three days."


def inputs(sections: frozenset[str] = frozenset({"audit"})) -> ReviewInputs:
    return ReviewInputs(
        sections=sections,
        setting="office",
        place_of_service="11",
        visit_type="Established patient",
        service_date=date(2026, 11, 25),
        billed_codes=(BilledCode("99213", "CPT"),),
        note_text=NOTE,
        rule_questions=QUESTIONS,
    )


@pytest.fixture(scope="module")
def client(icd_catalog) -> DemoModelClient:
    return DemoModelClient(DemoCodeBook(em_ladder=em_ladder, icd_name=icd_catalog.describe))


def test_the_demo_reads_the_questions_back_from_the_rules_block():
    asked = demo_rule_questions(render_rule_check_prompt(inputs()))

    assert [(item["ruleId"], item["question"]) for item in asked] == [(rule.id, rule.question) for rule in QUESTIONS]


async def test_the_demo_answers_every_question_of_a_read_the_same_way_every_time(client):
    first = (await review_note(client, inputs())).report.audit
    again = (await review_note(client, inputs())).report.audit

    assert first is not None and again is not None
    assert first.ruleChecks == again.ruleChecks
    assert [check.ruleId for check in first.ruleChecks] == [rule.id for rule in QUESTIONS]
    assert {check.answer for check in first.ruleChecks} <= {"flagged", "met", "not_applicable"}
    for check in first.ruleChecks:
        assert check.quote == ("" if check.answer == "not_applicable" else FIRST_LINE)


async def test_the_demo_answers_a_focused_check_as_it_answers_the_read(client):
    read = (await review_note(client, inputs())).report.audit
    checked = await ask_rule_checks(client, inputs(frozenset()))

    assert read is not None
    assert list(checked.checks) == read.ruleChecks
    assert [reply.input_tokens > 0 for reply in checked.replies] == [True]


async def test_a_demo_read_without_questions_returns_no_rule_answers(client):
    report = (await review_note(client, replace(inputs(), rule_questions=()))).report

    assert report.audit is not None and report.audit.ruleChecks == []


async def test_a_demo_read_judges_the_review_of_systems_and_the_exam(client):
    audit = (await review_note(client, inputs())).report.audit

    assert audit is not None and audit.reviewOfSystems is not None and audit.examination is not None
    assert (audit.reviewOfSystems.systems, audit.reviewOfSystems.minimal) == ([], True)
    assert audit.examination.systems == ["respiratory"]
