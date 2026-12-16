from __future__ import annotations

import pytest
from sqlalchemy import event
from sqlalchemy.exc import DBAPIError

from app.core.db import SessionFactory, is_lock_conflict
from app.core.model_prices import PriceBook
from app.models import AccessLog
from app.models.quality import AuditProject
from app.services import rule_copies
from app.services.project_rules import approve_rule
from app.services.rule_check_requests import ShownEstimate, start_checks
from tests.api.audit_helpers import project_id
from tests.api.rule_answer_helpers import EXAM_QUESTION, ROS_QUESTION, question_rule
from tests.api.rule_helpers import PRACTICE_RULES, asked, practice_drafted
from tests.api.test_confirm_locks import SHORT_WAIT, admin_of
from tests.builders import practice_with_provider

SHOWN = ShownEstimate(notes=0, cents=0, rule_ids=())
ROS_REQUEST = "Flag 99310 visits whose review of systems is one line."
REWORDED = {"question": EXAM_QUESTION, "codes": ["99310"]}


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


async def test_rewording_a_practice_rule_takes_every_open_projects_rules_lock_before_it_writes_the_access_log(
    harness, text_model, monkeypatch
):
    practice = await practice_with_provider(harness)
    drafted = await practice_drafted(
        harness, practice, text_model, ROS_REQUEST, rules=[asked(ROS_QUESTION, ROS_REQUEST, ["99310"])]
    )
    rule = drafted["rules"][0]["id"]
    approved = await harness.client.post(f"{PRACTICE_RULES}/{rule}/approve", headers=practice.admin)
    assert approved.status_code == 200, approved.text
    first, second = await project_id(harness, practice), await project_id(harness, practice)
    order: list[tuple[str, str]] = []
    held = rule_copies.hold_rules_lock

    async def holding(db, project: str) -> None:
        order.append(("rules lock", project))
        await held(db, project)

    def written(mapper, connection, row: AccessLog) -> None:
        order.append(("access row", row.action))

    monkeypatch.setattr(rule_copies, "hold_rules_lock", holding)
    event.listen(AccessLog, "before_insert", written)
    try:
        edited = await harness.client.put(f"{PRACTICE_RULES}/{rule}", headers=practice.admin, json=REWORDED)
    finally:
        event.remove(AccessLog, "before_insert", written)

    assert edited.status_code == 200, edited.text
    assert order == [("rules lock", first), ("rules lock", second), ("access row", "edited practice rule")]
