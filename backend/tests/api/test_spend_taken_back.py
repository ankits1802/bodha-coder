from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any

from sqlalchemy import select, update

from app.adapters.demo_model import DemoModelClient
from app.ai.contracts import ModelClient, ModelReply
from app.core.config import get_settings
from app.core.db import SessionFactory
from app.models import SourceRead, utcnow
from app.models.rule_answers import AuditRuleCheck
from app.worker import RateLimitPause, check_one
from tests.api.audit_helpers import project_id
from tests.api.rule_answer_helpers import (
    CHECK_MICROUSD,
    ROS_QUESTION,
    answered,
    check_reply,
    checking_deps,
    project_checks,
    question_rule,
    read_into,
    start_checks_as_shown,
    stored_answers,
)
from tests.builders import practice_with_provider
from tests.fakes import FakeModelClient
from tests.sources import detail, hold, split_next


@dataclass
class ChangedMeanwhile:
    model: ModelClient
    kind: type[AuditRuleCheck] | type[SourceRead]
    values: dict[str, Any]
    replies: list[ModelReply] = field(default_factory=list)

    async def generate(self, prompt: str, **asked: Any) -> ModelReply:
        async with SessionFactory() as db:
            await db.execute(update(self.kind).values(**self.values))
            await db.commit()
        self.replies.append(await self.model.generate(prompt, **asked))
        return self.replies[-1]


async def _checked_while(harness, icd_catalog, text_model, changed: dict[str, Any]) -> tuple[AuditRuleCheck, list[str]]:
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    note_id, _ = await read_into(harness, practice, icd_catalog, project, 1, report=answered())
    rule = await question_rule(harness, practice, project, text_model, ROS_QUESTION)
    assert (await start_checks_as_shown(harness, practice, project)).status_code == 200
    model = ChangedMeanwhile(FakeModelClient([check_reply((rule, "met", ""))]), AuditRuleCheck, changed)
    deps = replace(checking_deps(harness, icd_catalog), client=model)
    assert await check_one(deps, get_settings(), pause=RateLimitPause()) is True
    [check] = await project_checks(project)
    return check, [result for _, result, *_ in await stored_answers(note_id)]


async def test_a_rule_check_that_was_taken_back_keeps_its_spend_and_stores_no_answer(harness, icd_catalog, text_model):
    check, results = await _checked_while(harness, icd_catalog, text_model, {"started_at": utcnow()})

    assert (check.status, results) == ("running", [])
    assert (check.input_tokens, check.output_tokens, check.cost_microusd) == (100, 50, CHECK_MICROUSD)


async def test_a_rule_check_adds_its_spend_to_what_an_earlier_run_kept_meanwhile(harness, icd_catalog, text_model):
    earlier = {"input_tokens": 100, "output_tokens": 50, "cost_microusd": CHECK_MICROUSD}

    check, results = await _checked_while(harness, icd_catalog, text_model, earlier)

    assert (check.status, results) == ("answered", ["met"])
    assert (check.input_tokens, check.output_tokens, check.cost_microusd) == (200, 100, 2 * CHECK_MICROUSD)


async def test_a_file_reading_that_was_taken_back_keeps_its_spend_and_finds_nothing(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    held = await hold(harness, practice.admin)
    model = ChangedMeanwhile(DemoModelClient(None), SourceRead, {"started_at": utcnow()})

    assert await split_next(harness, icd_catalog, model) is True

    source = await detail(harness, practice.admin, held.json()["id"])
    async with SessionFactory() as db:
        read = (await db.scalars(select(SourceRead).where(SourceRead.source_id == source["id"]))).one()
    assert (source["state"], source["proposed"], read.status) == ("reading", [], "running")
    spent = (sum(reply.input_tokens for reply in model.replies), sum(reply.output_tokens for reply in model.replies))
    assert (read.input_tokens, read.output_tokens) == spent
    assert min(spent) > 0
