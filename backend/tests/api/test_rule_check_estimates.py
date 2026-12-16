from __future__ import annotations

from tests.api.audit_helpers import project_id
from tests.api.rule_answer_helpers import (
    EXAM_QUESTION,
    ROS_QUESTION,
    answered,
    checks_path,
    estimate_checks,
    project_checks,
    question_rule,
    read_into,
)
from tests.builders import Practice, practice_with_provider


async def _read_notes_and_a_question(harness, icd_catalog, text_model) -> tuple[Practice, str, str]:
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    for index in (1, 2):
        await read_into(harness, practice, icd_catalog, project, index, report=answered())
    rule = await question_rule(harness, practice, project, text_model, ROS_QUESTION)
    return practice, project, rule


async def test_a_start_after_more_notes_came_in_is_refused_until_the_new_figure_is_shown(
    harness, icd_catalog, text_model
):
    practice, project, rule = await _read_notes_and_a_question(harness, icd_catalog, text_model)
    shown = await estimate_checks(harness, practice, project)
    assert (shown["notes"], shown["rule_ids"]) == (2, [rule])
    await read_into(harness, practice, icd_catalog, project, 3, report=answered())

    refused = await harness.client.post(checks_path(project), headers=practice.admin, json=shown)

    assert (refused.status_code, refused.json()["error"]) == (409, "estimate_changed")
    assert await project_checks(project) == []
    again = await estimate_checks(harness, practice, project)
    assert again["notes"] == 3
    started = await harness.client.post(checks_path(project), headers=practice.admin, json=again)
    assert started.status_code == 200, started.text
    assert started.json() == {"done": 0, "total": 3}


async def test_a_start_is_refused_when_the_cost_is_now_higher_than_the_figure_shown(harness, icd_catalog, text_model):
    practice, project, _ = await _read_notes_and_a_question(harness, icd_catalog, text_model)
    shown = await estimate_checks(harness, practice, project)
    assert shown["cents"] >= 1
    cheaper = {**shown, "cents": shown["cents"] - 1}

    refused = await harness.client.post(checks_path(project), headers=practice.admin, json=cheaper)

    assert (refused.status_code, refused.json()["error"]) == (409, "estimate_changed")
    assert await project_checks(project) == []


async def test_a_start_asks_only_the_questions_that_were_shown(harness, icd_catalog, text_model):
    practice, project, rule = await _read_notes_and_a_question(harness, icd_catalog, text_model)
    shown = await estimate_checks(harness, practice, project)
    later = await question_rule(harness, practice, project, text_model, EXAM_QUESTION)

    started = await harness.client.post(checks_path(project), headers=practice.admin, json=shown)

    assert started.status_code == 200, started.text
    assert [check.rule_ids for check in await project_checks(project)] == [[rule], [rule]]
    assert (await estimate_checks(harness, practice, project))["rule_ids"] == [rule, later]
