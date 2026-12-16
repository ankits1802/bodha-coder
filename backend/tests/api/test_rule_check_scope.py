from __future__ import annotations

from app.ai.audit import RuleCheck
from app.ai.contracts import RuleQuestion
from app.core.config import get_settings
from app.core.db import SessionFactory
from app.models import Note
from app.services.rule_answers import store_read_answers
from app.worker import RateLimitPause, check_one
from tests.api.audit_helpers import project_id
from tests.api.rule_answer_helpers import (
    EXAM_QUESTION,
    HELD_QUOTE,
    ROS_QUESTION,
    answered,
    bill_again,
    check_reply,
    checking_deps,
    estimate_checks,
    project_checks,
    question_rule,
    read_into,
    start_checks_as_shown,
)
from tests.builders import practice_with_provider

OFFICE_VISIT = "99214, I10"


async def test_a_question_scoped_to_99214_is_offered_for_and_queued_on_the_notes_billed_99214_alone(
    harness, icd_catalog, text_model
):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    office, _ = await read_into(harness, practice, icd_catalog, project, 1, report=answered(), billed=OFFICE_VISIT)
    for index in (2, 3):
        await read_into(harness, practice, icd_catalog, project, index, report=answered())
    rule = await question_rule(harness, practice, project, text_model, ROS_QUESTION, codes=["99214"])

    assert (await estimate_checks(harness, practice, project))["notes"] == 1
    started = await start_checks_as_shown(harness, practice, project)

    assert started.status_code == 200, started.text
    assert started.json() == {"done": 0, "total": 1}
    assert [(check.note_id, check.rule_ids) for check in await project_checks(project)] == [(office, [rule])]


async def _answer_both(note_id: str, every: str, office: str) -> None:
    asked = (RuleQuestion(every, ROS_QUESTION), RuleQuestion(office, EXAM_QUESTION))
    answers = [RuleCheck(ruleId=every, answer="met"), RuleCheck(ruleId=office, answer="met")]
    async with SessionFactory() as db:
        note = await db.get_one(Note, note_id)
        await store_read_answers(db, note, note.current_analysis_id, asked, answers)
        await db.commit()


async def test_a_check_asks_only_what_its_note_still_lacks_within_its_codes_and_makes_no_call_when_nothing_is_left(
    harness, icd_catalog, text_model
):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    first, _ = await read_into(harness, practice, icd_catalog, project, 1, report=answered(), billed=OFFICE_VISIT)
    second, _ = await read_into(harness, practice, icd_catalog, project, 2, report=answered(), billed=OFFICE_VISIT)
    every = await question_rule(harness, practice, project, text_model, ROS_QUESTION)
    office = await question_rule(harness, practice, project, text_model, EXAM_QUESTION, codes=["99214"])
    assert (await start_checks_as_shown(harness, practice, project)).json() == {"done": 0, "total": 2}
    await _answer_both(first, every, office)
    await bill_again(second, "99215")
    deps = checking_deps(harness, icd_catalog, check_reply((every, "flagged", HELD_QUOTE)))

    for _ in range(2):
        assert await check_one(deps, get_settings(), pause=RateLimitPause()) is True

    [call] = deps.client.calls
    assert ROS_QUESTION in call.prompt and EXAM_QUESTION not in call.prompt
    ended = {check.note_id: (check.status, check.model) for check in await project_checks(project)}
    assert ended == {first: ("skipped", None), second: ("answered", "fake-gemini")}
