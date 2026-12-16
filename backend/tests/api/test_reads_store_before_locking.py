from __future__ import annotations

from dataclasses import replace

from sqlalchemy import Select, func, select
from sqlalchemy.exc import DBAPIError

from app.core.config import get_settings
from app.core.db import SessionFactory
from app.models import Analysis, Note
from app.services.rule_checks import RULES_LOCK
from app.worker import process_one
from tests.api.audit_helpers import file_for, project_id, upload_into
from tests.api.quality_helpers import read_as
from tests.builders import analysis_deps, marisol_report, patient_named, practice_with_provider
from tests.fakes import FakeStore, ScriptedReviewer

FREE = {"analysis": True, "note": True, "project rules": True}


async def _row_free(query: Select) -> bool:
    async with SessionFactory() as other:
        try:
            await other.execute(query.with_for_update(nowait=True))
        except DBAPIError:
            return False
        return True


async def _rules_free(project: str) -> bool:
    lock = func.pg_try_advisory_xact_lock(func.hashtextextended(RULES_LOCK + project, 0))
    async with SessionFactory() as other:
        return bool(await other.scalar(select(lock)))


class LockWatchingStore(FakeStore):
    def __init__(self, objects: dict[str, bytes], project: str) -> None:
        super().__init__()
        self.objects, self.project = objects, project
        self.seen: dict[str, dict[str, bool]] = {}

    async def put(self, key: str, data: bytes, *, content_type: str) -> None:
        if "/analyses/" in key:
            self.seen[key] = {
                "analysis": await _row_free(select(Analysis.id)),
                "note": await _row_free(select(Note.id)),
                "project rules": await _rules_free(self.project),
            }
        await super().put(key, data, content_type=content_type)


async def test_a_read_writes_its_answer_and_prompt_record_while_it_holds_no_row_or_project_lock(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    assert (await upload_into(harness, practice, project, {file_for(1): "99213"})).status_code == 200
    store = LockWatchingStore(harness.store.objects, project)
    reviewer = ScriptedReviewer(read_as(marisol_report(), patient_named(1)))
    deps = replace(analysis_deps(harness, icd_catalog, reviewer), store=store)

    assert await process_one(deps, get_settings()) is True

    async with SessionFactory() as db:
        analysis = await db.scalar(select(Analysis))
    assert analysis.status == "succeeded"
    assert store.seen == {analysis.response_key: FREE, analysis.prompt_key: FREE}
    assert {analysis.response_key, analysis.prompt_key} <= set(harness.store.objects)
