from __future__ import annotations

from app.ai.audit import RuleCheck
from app.ai.contracts import RuleQuestion
from app.core.db import SessionFactory
from app.models import Analysis, Note
from app.services.analysis import request_analysis
from app.services.rule_answers import answers_for_notes, forget_answers, quotes_for_note, store_read_answers
from tests.api.audit_helpers import project_id
from tests.api.rule_answer_helpers import (
    EXAM_QUESTION,
    HELD_QUOTE,
    ROS_QUESTION,
    answered,
    hit_pairs,
    question_rule,
    read_into,
    stored_answers,
)
from tests.api.rule_helpers import PRACTICE_RULES, asked, practice_drafted, rules_path
from tests.builders import practice_with_provider, read_next_note


async def _read_again(harness, icd_catalog, note_id: str, *checks: RuleCheck) -> None:
    async with SessionFactory() as db:
        note = await db.get_one(Note, note_id)
        note.status = "queued"
        await request_analysis(db, note, reason="read again")
        await db.commit()
    await read_next_note(harness, icd_catalog, answered(*checks))


async def test_a_read_asks_only_the_approved_questions_and_stores_the_answers_before_hits(
    harness, icd_catalog, text_model
):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    ros = await question_rule(harness, practice, project, text_model, ROS_QUESTION)
    await question_rule(harness, practice, project, text_model, EXAM_QUESTION, approve=False)

    note, reviewer = await read_into(
        harness,
        practice,
        icd_catalog,
        project,
        1,
        report=answered(RuleCheck(ruleId=ros, answer="flagged", quote=HELD_QUOTE)),
    )

    assert reviewer.calls[0].rule_questions == (RuleQuestion(ros, ROS_QUESTION),)
    assert await stored_answers(note) == [(ros, "flagged", HELD_QUOTE, True, False)]
    assert (ros, note) in await hit_pairs(project)
    async with SessionFactory() as db:
        assert await answers_for_notes(db, project, [note]) == {note: {ros: "flagged"}}
        assert await quotes_for_note(db, note) == {ros: HELD_QUOTE}
        stored = await db.get_one(Note, note)
        analysis = await db.get_one(Analysis, stored.current_analysis_id)
        assert analysis.context["rule_questions"] == [ros]


async def test_a_later_read_replaces_the_answers_of_the_note(harness, icd_catalog, text_model):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    ros = await question_rule(harness, practice, project, text_model, ROS_QUESTION)
    note, _ = await read_into(
        harness,
        practice,
        icd_catalog,
        project,
        1,
        report=answered(RuleCheck(ruleId=ros, answer="flagged", quote=HELD_QUOTE)),
    )

    await _read_again(harness, icd_catalog, note, RuleCheck(ruleId=ros, answer="met", quote=""))

    assert await stored_answers(note) == [(ros, "met", None, True, False)]
    assert (ros, note) not in await hit_pairs(project)
    async with SessionFactory() as db:
        assert await quotes_for_note(db, note) == {ros: None}

    await _read_again(harness, icd_catalog, note)

    assert await stored_answers(note) == []


async def test_a_later_read_replaces_only_the_answers_to_the_questions_it_asked(harness, icd_catalog, text_model):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    ros = await question_rule(harness, practice, project, text_model, ROS_QUESTION)
    exam = await question_rule(harness, practice, project, text_model, EXAM_QUESTION)
    first = answered(
        RuleCheck(ruleId=ros, answer="flagged", quote=HELD_QUOTE), RuleCheck(ruleId=exam, answer="met", quote="")
    )
    note, _ = await read_into(harness, practice, icd_catalog, project, 1, report=first)
    await _edited(harness, practice, f"{rules_path(project)}/{exam}", EXAM_QUESTION, ["99214"])

    await _read_again(harness, icd_catalog, note, RuleCheck(ruleId=ros, answer="met", quote=""))

    assert await stored_answers(note) == sorted([(ros, "met", None, True, False), (exam, "met", None, True, False)])


async def test_a_note_whose_audit_has_no_approved_question_is_asked_nothing(harness, icd_catalog, text_model):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    await question_rule(harness, practice, project, text_model, ROS_QUESTION, approve=False)

    note, reviewer = await read_into(harness, practice, icd_catalog, project, 1, report=answered())

    assert reviewer.calls[0].rule_questions == ()
    assert await stored_answers(note) == []
    async with SessionFactory() as db:
        assert await answers_for_notes(db, project, [note]) == {}
        assert await answers_for_notes(db, project, []) == {}


async def test_an_edited_question_forgets_its_answers_and_an_answer_to_the_old_wording_is_never_kept(
    harness, icd_catalog, text_model
):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    ros = await question_rule(harness, practice, project, text_model, ROS_QUESTION)
    flagged = RuleCheck(ruleId=ros, answer="flagged", quote=HELD_QUOTE)
    note, _ = await read_into(harness, practice, icd_catalog, project, 1, report=answered(flagged))

    async with SessionFactory() as db:
        await forget_answers(db, ros)
        await db.commit()
    assert await stored_answers(note) == []

    async with SessionFactory() as db:
        stored = await db.get_one(Note, note)
        old_wording = (RuleQuestion(ros, "Is the review of systems missing?"),)
        await store_read_answers(db, stored, stored.current_analysis_id, old_wording, [flagged])
        await db.commit()
    assert await stored_answers(note) == []


async def _edited(harness, practice, path: str, question: str, codes: list[str]) -> None:
    edited = await harness.client.put(path, headers=practice.admin, json={"question": question, "codes": codes})
    assert edited.status_code == 200, edited.text


async def test_rewording_a_project_question_forgets_its_answers_and_a_change_of_codes_keeps_them(
    harness, icd_catalog, text_model
):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    ros = await question_rule(harness, practice, project, text_model, ROS_QUESTION)
    met = RuleCheck(ruleId=ros, answer="met", quote=HELD_QUOTE)
    note, _ = await read_into(harness, practice, icd_catalog, project, 1, report=answered(met))
    path = f"{rules_path(project)}/{ros}"

    await _edited(harness, practice, path, ROS_QUESTION, ["99214"])
    assert await stored_answers(note) == [(ros, "met", HELD_QUOTE, True, False)]

    await _edited(harness, practice, path, EXAM_QUESTION, [])
    assert await stored_answers(note) == []


async def _practice_question(harness, practice, text_model) -> str:
    asking = asked(ROS_QUESTION, ROS_QUESTION)
    [rule] = (await practice_drafted(harness, practice, text_model, ROS_QUESTION, rules=[asking]))["rules"]
    approved = await harness.client.post(f"{PRACTICE_RULES}/{rule['id']}/approve", headers=practice.admin)
    assert approved.status_code == 200, approved.text
    return rule["id"]


async def test_rewording_a_practice_question_forgets_the_answers_of_its_copy_in_each_open_audit(
    harness, icd_catalog, text_model
):
    practice = await practice_with_provider(harness)
    rule = await _practice_question(harness, practice, text_model)
    project = await project_id(harness, practice)
    listed = (await harness.client.get(rules_path(project), headers=practice.admin)).json()["rules"]
    copy = next(item["id"] for item in listed if item["practice_rule_id"] == rule)
    flagged = RuleCheck(ruleId=copy, answer="flagged", quote=HELD_QUOTE)
    note, _ = await read_into(harness, practice, icd_catalog, project, 1, report=answered(flagged))
    assert await stored_answers(note) == [(copy, "flagged", HELD_QUOTE, True, False)]

    await _edited(harness, practice, f"{PRACTICE_RULES}/{rule}", ROS_QUESTION, ["99214"])
    assert await stored_answers(note) == [(copy, "flagged", HELD_QUOTE, True, False)]

    await _edited(harness, practice, f"{PRACTICE_RULES}/{rule}", EXAM_QUESTION, [])
    assert await stored_answers(note) == []
