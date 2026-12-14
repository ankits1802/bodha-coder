from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from sqlalchemy import event, select

from app.core.db import SessionFactory, engine
from app.models import Note
from app.services.audit_rows import audit_rows
from tests.api.audit_helpers import file_for, project_id, upload_into
from tests.builders import BILLED, Harness, Practice, practice_with_provider

UNKNOWN_PROJECT = "no-such-project"
VERDICTS = "audit_verdicts"


@contextmanager
def statements_run() -> Iterator[list[str]]:
    seen: list[str] = []

    def record(**sent: Any) -> None:
        seen.append(sent["statement"])

    event.listen(engine.sync_engine, "before_cursor_execute", record, named=True)
    try:
        yield seen
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", record)


def relations_named(plan: Any, name: str) -> int:
    if isinstance(plan, dict):
        own = plan.get("Relation Name") == name
        return own + sum(relations_named(value, name) for value in plan.values())
    if isinstance(plan, list):
        return sum(relations_named(item, name) for item in plan)
    return 0


async def uploaded_project(harness: Harness) -> tuple[Practice, str]:
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    uploaded = await upload_into(harness, practice, project, {file_for(1): BILLED, file_for(2): BILLED})
    assert uploaded.status_code == 200, uploaded.text
    return practice, project


async def test_a_page_of_audit_notes_reads_its_rows_and_their_total_in_one_statement(harness):
    practice, project = await uploaded_project(harness)

    with statements_run() as statements:
        page = (await harness.client.get(f"/api/audits/{project}/notes", headers=practice.admin)).json()

    assert (len(page["items"]), page["total"]) == (2, 2)
    assert len([statement for statement in statements if VERDICTS in statement]) == 1


async def test_a_page_past_the_last_audit_note_is_empty_and_still_counts_every_note(harness):
    practice, project = await uploaded_project(harness)
    path = f"/api/audits/{project}/notes"

    page = (await harness.client.get(path, headers=practice.admin, params={"offset": 50})).json()

    assert page == {"items": [], "total": 2, "offset": 50, "page_size": 50}


async def test_the_outcome_of_an_audit_note_looks_up_its_latest_verdict_in_one_place():
    rows = audit_rows(Note.project_id == UNKNOWN_PROJECT).subquery()
    async with SessionFactory() as db:
        connection = await db.connection()
        statement = select(rows.c.audited, rows.c.outcome)
        sql = statement.compile(dialect=connection.dialect, compile_kwargs={"literal_binds": True})
        [[plan]] = (await connection.exec_driver_sql(f"EXPLAIN (FORMAT JSON) {sql}")).all()

    assert relations_named(json.loads(plan) if isinstance(plan, str) else plan, VERDICTS) == 1
