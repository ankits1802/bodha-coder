from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any

from app.ai.contracts import ModelReply
from app.core.config import get_settings
from app.worker import RateLimitPause, check_one
from tests.api.audit_helpers import project_id
from tests.api.rule_answer_helpers import (
    CHECK_MICROUSD,
    FAKE_MODEL,
    ROS_QUESTION,
    answered,
    check_reply,
    checking_deps,
    estimate_checks,
    hit_pairs,
    project_checks,
    question_rule,
    read_into,
    start_checks_as_shown,
    stored_answers,
)
from tests.builders import Harness, Practice, practice_with_provider

CLOSED_FIRST = "the project was closed before this note was checked"


@dataclass
class ClosingModel:
    harness: Harness
    practice: Practice
    project: str
    answer: str
    calls: list[str] = field(default_factory=list)

    async def generate(self, prompt: str, *, schema: Any, pdf: bytes | None = None, system: str | None = None):
        self.calls.append(prompt)
        closed = await self.harness.client.post(f"/api/audits/{self.project}/close", headers=self.practice.admin)
        assert closed.status_code == 200, closed.text
        return ModelReply(text=self.answer, model=FAKE_MODEL, input_tokens=100, output_tokens=50)


async def test_closing_a_project_cancels_its_queued_checks_and_a_check_in_flight_keeps_its_spend_but_no_answer(
    harness, icd_catalog, text_model
):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    notes = sorted(
        [(await read_into(harness, practice, icd_catalog, project, index, report=answered()))[0] for index in (1, 2)]
    )
    rule = await question_rule(harness, practice, project, text_model, ROS_QUESTION)
    assert (await start_checks_as_shown(harness, practice, project)).status_code == 200
    model = ClosingModel(harness, practice, project, check_reply((rule, "flagged", "")))
    deps = replace(checking_deps(harness, icd_catalog), client=model)

    assert await check_one(deps, get_settings(), pause=RateLimitPause()) is True
    assert await check_one(deps, get_settings(), pause=RateLimitPause()) is False

    assert len(model.calls) == 1
    checks = await project_checks(project)
    ended = {(check.status, check.model, check.cost_microusd, check.error) for check in checks}
    assert ended == {("skipped", FAKE_MODEL, CHECK_MICROUSD, None), ("skipped", None, None, CLOSED_FIRST)}
    assert [await stored_answers(note) for note in notes] == [[], []]
    assert await hit_pairs(project) == set()
    estimate = await estimate_checks(harness, practice, project)
    assert (estimate["notes"], estimate["cents"]) == (0, 0)
    progress = await harness.client.get(f"/api/audits/{project}/rules/checks", headers=practice.admin)
    assert progress.json() == {"done": 0, "total": 0}
