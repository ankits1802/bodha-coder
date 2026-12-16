from __future__ import annotations

import pytest
from sqlalchemy.exc import DBAPIError

from app.core.db import SessionFactory, is_lock_conflict
from app.core.model_prices import PriceBook
from app.models.quality import AuditProject
from app.services.project_rules import approve_rule
from app.services.rule_check_requests import ShownEstimate, start_checks
from tests.api.audit_helpers import project_id
from tests.api.rule_answer_helpers import ROS_QUESTION, question_rule
from tests.api.test_confirm_locks import SHORT_WAIT, admin_of
from tests.builders import practice_with_provider

SHOWN = ShownEstimate(notes=0, cents=0, rule_ids=())


async def test_a_rule_change_and_a_check_start_wait_for_a_close_that_holds_the_project(harness, text_model):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    rule = await question_rule(harness, practice, project, text_model, ROS_QUESTION, approve=False)
    actor = admin_of(practice.id)

    async with SessionFactory() as closing, SessionFactory() as changing, SessionFactory() as starting:
        await closing.get(AuditProject, project, with_for_update=True)
        await changing.execute(SHORT_WAIT)
        await starting.execute(SHORT_WAIT)
        with pytest.raises(DBAPIError) as approving:
            await approve_rule(changing, actor, project, rule)
        with pytest.raises(DBAPIError) as started:
            await start_checks(starting, actor, project, SHOWN, prices=PriceBook({}), model="gemini")
        await closing.rollback()

    assert is_lock_conflict(approving.value)
    assert is_lock_conflict(started.value)
