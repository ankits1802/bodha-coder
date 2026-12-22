from __future__ import annotations

from collections.abc import Iterable, Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Analysis, Decision, Note, Suggestion
from app.services.finding import WITH_RAISE, Finding
from app.services.pointer_decisions import POINTER_KEY, read_pointer_key
from app.services.routing import CHANGE_KINDS

__all__ = [
    "decided_findings",
    "finding_from",
    "note_decisions",
    "standing_decisions",
    "standing_pointers",
    "still_stands",
]

REPLACED_DOCUMENT_READ = "document"
DEFAULT_CHOICE = "default_choice"
Proposal = tuple[object, ...]


def finding_from(row: Suggestion) -> Finding:
    detail = dict(row.detail)
    default_choice = detail.pop(DEFAULT_CHOICE, "accept")
    return Finding(
        kind=row.kind,
        key=row.key,
        action=row.action,
        title=row.title,
        reasoning=row.reasoning,
        code_before=row.code_before,
        code_after=row.code_after,
        evidence=tuple(row.evidence),
        severity=row.severity,
        detail=detail,
        default_choice=default_choice,
    )


def still_stands(chosen_on: Finding | None, now: Finding) -> bool:
    if now.kind not in CHANGE_KINDS:
        return True
    return chosen_on is not None and _proposal(chosen_on) == _proposal(now)


def _proposal(finding: Finding) -> Proposal:
    detail = finding.detail
    on_visit = bool(detail.get("on_visit"))
    codes = () if on_visit else (finding.code_before, finding.code_after)
    asked = (finding.kind, finding.action, finding.default_choice, *codes)
    return (*asked, detail.get("units"), detail.get("modifier"), on_visit, detail.get(WITH_RAISE))


async def note_decisions(db: AsyncSession, note_id: str) -> list[Decision]:
    rows = await db.scalars(select(Decision).where(Decision.note_id == note_id).order_by(Decision.created_at))
    return list(rows.all())


async def standing_decisions(db: AsyncSession, note: Note, findings: Iterable[Finding]) -> list[Decision]:
    current = {finding.key: finding for finding in findings}
    rows = await note_decisions(db, note.id)
    asked = [row for row in rows if row.suggestion_key in current and row.analysis_id != note.current_analysis_id]
    earlier = await decided_findings(db, asked)
    return [row for row in rows if _applies(row, current.get(row.suggestion_key), earlier, note.current_analysis_id)]


def _applies(
    row: Decision, now: Finding | None, earlier: dict[tuple[str, str], Finding], analysis_id: str | None
) -> bool:
    if now is None or row.analysis_id == analysis_id:
        return True
    return still_stands(earlier.get((row.analysis_id, row.suggestion_key)), now)


async def decided_findings(db: AsyncSession, decisions: Sequence[Decision]) -> dict[tuple[str, str], Finding]:
    if not decisions:
        return {}
    found = await db.scalars(
        select(Suggestion).where(
            Suggestion.analysis_id.in_({row.analysis_id for row in decisions}),
            Suggestion.key.in_({row.suggestion_key for row in decisions}),
        )
    )
    return {(row.analysis_id, row.key): finding_from(row) for row in found}


async def standing_pointers(db: AsyncSession, note_id: str) -> dict[str, tuple[str, ...]]:
    replaced = await db.scalar(
        select(func.max(Analysis.created_at)).where(
            Analysis.note_id == note_id, Analysis.reason == REPLACED_DOCUMENT_READ
        )
    )
    chosen = select(Decision.suggestion_key).where(
        Decision.note_id == note_id, Decision.suggestion_key.startswith(POINTER_KEY)
    )
    if replaced is not None:
        chosen = chosen.where(Decision.created_at >= replaced)
    keys = await db.scalars(chosen.order_by(Decision.created_at))
    return dict(parsed for key in keys if (parsed := read_pointer_key(key)) is not None)
