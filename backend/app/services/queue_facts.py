from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.codes.billing_codes import Code
from app.models import Analysis, CodeSet, Note, Suggestion
from app.services.analysis import STOPPED_WHILE_READING
from app.services.audit_rows import SUPPORTED_ACTIONS, bodha_level
from app.services.finding import VISIT_KIND
from app.services.job_control import QUOTA_GIVEN_UP, STORAGE_REASON, TIMED_OUT_REASON, UNEXPECTED_REASON
from app.services.upload_runs import runs_by_batch

__all__ = [
    "PageFacts",
    "VisitLevel",
    "billed_by_note",
    "changes_by_analysis",
    "failures_by_note",
    "page_facts",
    "short_failure",
    "visit_levels",
]

FAILED = "failed"
SHORT_FAILURES = {
    TIMED_OUT_REASON: "timed out",
    STORAGE_REASON: "storage or network error",
    STOPPED_WHILE_READING: "reading stopped",
    QUOTA_GIVEN_UP: "model quota reached",
}
UNEXPECTED = "unexpected error"


@dataclass(frozen=True)
class VisitLevel:
    action: str
    code: str | None


@dataclass(frozen=True)
class PageFacts:
    billed: dict[str, list[str]]
    changes: dict[str, list[str]]
    visits: dict[str, VisitLevel]
    failures: dict[str, str | None]
    runs: dict[str, str]

    def of(self, note: Note) -> dict[str, Any]:
        visit = self.visits.get(note.current_analysis_id or "")
        return {
            "billed": self.billed.get(note.id, []),
            "suggested": self.changes.get(note.current_analysis_id or "", []),
            "em_action": visit.action if visit else None,
            "visit_code": visit.code if visit else None,
            "impact_cents": note.impact_cents,
            "batch_id": self.runs.get(note.batch_id or ""),
            "failure": self.failures.get(note.id),
        }


async def page_facts(db: AsyncSession, notes: list[Note]) -> PageFacts:
    analysis_ids = [note.current_analysis_id for note in notes if note.current_analysis_id]
    return PageFacts(
        billed=await billed_by_note(db, [note.id for note in notes]),
        changes=await changes_by_analysis(db, analysis_ids),
        visits=await visit_levels(db, analysis_ids),
        failures=await failures_by_note(db, [note.id for note in notes if note.status == FAILED]),
        runs=await runs_by_batch(db, {note.batch_id for note in notes if note.batch_id}),
    )


def short_failure(error: str | None) -> str | None:
    if not error:
        return None
    if error in SHORT_FAILURES:
        return SHORT_FAILURES[error]
    if error.startswith(UNEXPECTED_REASON):
        return UNEXPECTED
    return error.rstrip(".")


async def billed_by_note(db: AsyncSession, note_ids: list[str]) -> dict[str, list[str]]:
    if not note_ids:
        return {}
    latest = (
        select(CodeSet.note_id, func.max(CodeSet.revision).label("revision"))
        .where(CodeSet.note_id.in_(note_ids), CodeSet.kind == "billed")
        .group_by(CodeSet.note_id)
        .subquery()
    )
    rows = await db.execute(
        select(CodeSet.note_id, CodeSet.codes)
        .join(latest, and_(CodeSet.note_id == latest.c.note_id, CodeSet.revision == latest.c.revision))
        .where(CodeSet.kind == "billed")
    )
    return {note_id: [Code.from_json(item).label() for item in codes] for note_id, codes in rows}


async def changes_by_analysis(db: AsyncSession, analysis_ids: list[str]) -> dict[str, list[str]]:
    if not analysis_ids:
        return {}
    rows = await db.execute(
        select(Suggestion.analysis_id, Suggestion.code_after)
        .where(
            Suggestion.analysis_id.in_(analysis_ids),
            Suggestion.code_after.is_not(None),
            Suggestion.action.in_(SUPPORTED_ACTIONS),
        )
        .order_by(Suggestion.kind)
    )
    found: dict[str, list[str]] = {}
    for analysis_id, code in rows:
        found.setdefault(analysis_id, []).append(code)
    return found


async def visit_levels(db: AsyncSession, analysis_ids: list[str]) -> dict[str, VisitLevel]:
    if not analysis_ids:
        return {}
    rows = await db.execute(
        select(Suggestion.analysis_id, Suggestion.action, bodha_level()).where(
            Suggestion.analysis_id.in_(analysis_ids), Suggestion.kind == VISIT_KIND
        )
    )
    return {analysis_id: VisitLevel(action, code) for analysis_id, action, code in rows.tuples()}


async def failures_by_note(db: AsyncSession, note_ids: list[str]) -> dict[str, str | None]:
    if not note_ids:
        return {}
    rows = await db.execute(
        select(Analysis.note_id, Analysis.error)
        .where(Analysis.note_id.in_(note_ids), Analysis.status == FAILED)
        .distinct(Analysis.note_id)
        .order_by(Analysis.note_id, Analysis.revision.desc())
    )
    return {note_id: short_failure(error) for note_id, error in rows.tuples()}
