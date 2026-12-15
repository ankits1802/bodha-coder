from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from app.core.db import SessionFactory, is_lock_conflict
from app.core.errors import Conflict
from app.models.quality import AuditVerdict
from app.services.audit_projects import close_project, open_project
from app.services.review_actions import open_note
from tests.api.audit_helpers import project_id, read_audit_note
from tests.api.quality_helpers import matching_report
from tests.builders import practice_with_provider

SHORT_WAIT = text("SET LOCAL lock_timeout = '200ms'")
NOT_OPEN = "this note is not open for review"


def admin_of(practice_id: str) -> SimpleNamespace:
    return SimpleNamespace(practice_id=practice_id, role="admin")


async def _verdicts(note_id: str) -> int:
    async with SessionFactory() as db:
        return await db.scalar(select(func.count(AuditVerdict.id)).where(AuditVerdict.note_id == note_id)) or 0


async def test_a_note_being_confirmed_is_held_until_the_confirm_ends_and_is_then_seen_as_audited(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    note_id = await read_audit_note(harness, practice, icd_catalog, await project_id(harness, practice), 1)
    actor = admin_of(practice.id)

    async with SessionFactory() as first, SessionFactory() as second:
        held = await open_note(first, actor, note_id)
        await second.execute(SHORT_WAIT)
        with pytest.raises(DBAPIError) as waited:
            await open_note(second, actor, note_id)
        assert is_lock_conflict(waited.value)
        held.status = "audited"
        await first.commit()

    async with SessionFactory() as later:
        with pytest.raises(Conflict, match=NOT_OPEN):
            await open_note(later, actor, note_id)


async def test_two_confirms_of_one_audit_note_sent_at_once_record_one_verdict(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    note_id = await read_audit_note(harness, practice, icd_catalog, project, 1, report=matching_report())

    replies = await asyncio.gather(
        *(harness.client.post(f"/api/notes/{note_id}/approve", headers=practice.admin) for _ in "ab")
    )

    assert sorted(reply.status_code for reply in replies) == [200, 409], [reply.text for reply in replies]
    assert await _verdicts(note_id) == 1


async def test_an_upload_holds_its_project_open_until_it_ends_and_never_stops_another_upload(harness):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    actor = admin_of(practice.id)

    async with SessionFactory() as uploading, SessionFactory() as other, SessionFactory() as closing:
        await open_project(uploading, actor, project, held=True)
        assert (await open_project(other, actor, project, held=True)).id == project
        await closing.execute(SHORT_WAIT)
        with pytest.raises(DBAPIError) as waited:
            await close_project(closing, actor, project)
        assert is_lock_conflict(waited.value)
