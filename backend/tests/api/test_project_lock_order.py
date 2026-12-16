from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import event

from app.core.db import engine
from app.models import AccessLog
from tests.api.audit_helpers import project_id
from tests.api.rule_answer_helpers import EXAM_QUESTION, ROS_QUESTION
from tests.api.rule_helpers import PRACTICE_RULES, asked, practice_drafted
from tests.builders import practice_with_provider

PROJECT_ROW = "project row"
PROJECT_LOCK = re.compile(r"\bFROM audit_projects\b.*\bFOR (UPDATE|SHARE)\b", re.DOTALL)
ROS_REQUEST = "Flag 99310 visits whose review of systems is one line."
REWORDED = {"question": EXAM_QUESTION, "codes": ["99310"]}


@contextmanager
def lock_order() -> Iterator[list[str]]:
    order: list[str] = []

    def locking(conn, cursor, statement: str, *rest) -> None:
        if PROJECT_LOCK.search(statement):
            order.append(PROJECT_ROW)

    def writing(mapper, connection, row: AccessLog) -> None:
        order.append(row.action)

    event.listen(engine.sync_engine, "before_cursor_execute", locking)
    event.listen(AccessLog, "before_insert", writing)
    try:
        yield order
    finally:
        event.remove(AccessLog, "before_insert", writing)
        event.remove(engine.sync_engine, "before_cursor_execute", locking)


def locked_before_logged(order: list[str], action: str) -> bool:
    return PROJECT_ROW in order and action in order and order.index(PROJECT_ROW) < order.index(action)


async def test_closing_a_project_and_changing_a_practice_rule_lock_the_project_before_they_write_the_access_log(
    harness, text_model
):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    drafted = await practice_drafted(
        harness, practice, text_model, ROS_REQUEST, rules=[asked(ROS_QUESTION, ROS_REQUEST, ["99310"])]
    )
    rule = f"{PRACTICE_RULES}/{drafted['rules'][0]['id']}"

    with lock_order() as approving:
        approved = await harness.client.post(f"{rule}/approve", headers=practice.admin)
    with lock_order() as rewording:
        reworded = await harness.client.put(rule, headers=practice.admin, json=REWORDED)
    with lock_order() as removing:
        removed = await harness.client.delete(rule, headers=practice.admin)
    with lock_order() as closing:
        closed = await harness.client.post(f"/api/audits/{project}/close", headers=practice.admin)

    assert [approved.status_code, reworded.status_code, removed.status_code, closed.status_code] == [200] * 4
    assert locked_before_logged(approving, "approved practice rule")
    assert locked_before_logged(rewording, "edited practice rule")
    assert locked_before_logged(removing, "removed practice rule")
    assert locked_before_logged(closing, "closed bulk audit project")
