from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Actor
from app.models import Analysis, Note, PassageNote, Practice
from app.services.analysis_records import derive_analysis, save_findings
from app.services.audit_guard import in_scope, outside_audits
from app.services.audit_log import record_activity
from app.services.code_sets import latest_codes
from app.services.copied_text_window import repeat_visits_view
from app.services.finding import REPEAT_VISIT_SOURCE, Finding
from app.services.pattern_findings import repeat_findings
from app.services.placement import current_findings, refresh_placement
from app.services.repeat_visit_settings import (
    SETUP_KEY,
    RepeatWindow,
    checked_settings,
    longest_days,
    repeat_settings,
    settings_detail,
    stored_settings,
)

__all__ = [
    "REFRESH_REASON",
    "SAVED",
    "rederive_repeat_visit",
    "refresh_later_visits",
    "refresh_ready_notes",
    "save_repeat_settings",
]

REFRESH_REASON = "repeat_visits"
SAVED = "repeat visits saved"
READY = "ready"


@dataclass(frozen=True)
class RepeatChange:
    current: Analysis
    kept: list[Finding]
    fresh: list[Finding]


async def save_repeat_settings(
    db: AsyncSession,
    actor: Actor,
    *,
    windows: Sequence[RepeatWindow],
    skip_specialties: Sequence[str],
    include_facility_rounds: bool,
) -> dict[str, Any]:
    settings = checked_settings(windows, skip_specialties, include_facility_rounds=include_facility_rounds)
    practice = await db.get_one(Practice, actor.practice_id, with_for_update=True, populate_existing=True)
    practice.setup = {**practice.setup, SETUP_KEY: stored_settings(settings)}
    record_activity(db, actor, SAVED, practice_id=practice.id, detail=settings_detail(settings))
    await refresh_ready_notes(db, practice.id)
    await db.commit()
    return repeat_visits_view(settings)


async def refresh_later_visits(db: AsyncSession, note: Note) -> int:
    row = await db.scalar(select(PassageNote).where(PassageNote.note_id == note.id))
    if row is None or row.patient_key is None:
        return 0
    settings = repeat_settings(await db.get_one(Practice, row.practice_id))
    if not settings.windows:
        return 0
    last = row.service_date + timedelta(days=longest_days(settings.windows) - 1)
    later = (
        select(Note)
        .join(PassageNote, PassageNote.note_id == Note.id)
        .where(
            PassageNote.practice_id == row.practice_id,
            PassageNote.provider_id == row.provider_id,
            PassageNote.patient_key == row.patient_key,
            PassageNote.service_date.between(row.service_date, last),
            Note.id != note.id,
            in_scope(note.project_id),
        )
    )
    return await _rederive_each(db, later)


async def refresh_ready_notes(db: AsyncSession, practice_id: str) -> int:
    return await _rederive_each(db, select(Note).where(Note.practice_id == practice_id, outside_audits()))


async def rederive_repeat_visit(db: AsyncSession, note: Note) -> bool:
    if await _repeat_change(db, note) is None:
        return False
    locked = await db.scalar(
        select(Note)
        .where(Note.id == note.id)
        .with_for_update(skip_locked=True)
        .execution_options(populate_existing=True)
    )
    if locked is None:
        return False
    change = await _repeat_change(db, locked)
    if change is None:
        return False
    derived = await derive_analysis(db, locked, change.current, reason=REFRESH_REASON, context=change.current.context)
    save_findings(db, derived, [*change.kept, *change.fresh])
    await db.flush()
    await refresh_placement(db, locked)
    return True


async def _rederive_each(db: AsyncSession, notes: Select[tuple[Note]]) -> int:
    ready = notes.where(Note.status == READY, Note.current_analysis_id.is_not(None))
    found = list((await db.scalars(ready.order_by(Note.service_date, Note.id))).all())
    return sum([await rederive_repeat_visit(db, note) for note in found])


async def _repeat_change(db: AsyncSession, note: Note) -> RepeatChange | None:
    if note.status != READY or note.current_analysis_id is None:
        return None
    current = await db.get_one(Analysis, note.current_analysis_id)
    findings = await current_findings(db, note)
    stale = [item for item in findings if _is_repeat(item)]
    fresh = await repeat_findings(db, note, current, await latest_codes(db, note.id, "billed"))
    if fresh == stale:
        return None
    return RepeatChange(current, [item for item in findings if not _is_repeat(item)], fresh)


def _is_repeat(finding: Finding) -> bool:
    return finding.kind == "audit_risk" and finding.detail.get("source") == REPEAT_VISIT_SOURCE
