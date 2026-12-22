from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.contracts import ReviewReport
from app.codes.billing_codes import Code
from app.models import Analysis, Note, Suggestion
from app.services.copied_text import copied_text_findings, mark_crossings
from app.services.finding import Finding
from app.services.outside_ai import FINDING_KEY, outside_ai_finding
from app.services.repeat_visits import repeat_visit_findings
from app.services.standing_choices import finding_from
from app.services.stated_codes import stated_code_findings

__all__ = [
    "AUDIT_SECTION",
    "audits_patterns",
    "kept_outside_ai",
    "outside_ai_findings",
    "pattern_findings",
    "repeat_findings",
]

AUDIT_SECTION = "audit"


def audits_patterns(analysis: Analysis) -> bool:
    return AUDIT_SECTION in analysis.context.get("sections", ())


async def pattern_findings(
    db: AsyncSession, note: Note, analysis: Analysis, billed: Sequence[Code], *, at: datetime
) -> list[Finding]:
    stated = await stated_code_findings(db, note, billed)
    if not audits_patterns(analysis):
        await mark_crossings(db, note.id, at=at)
        return stated
    return [*stated, *await copied_text_findings(db, note, at=at), *await repeat_visit_findings(db, note, billed)]


async def repeat_findings(db: AsyncSession, note: Note, analysis: Analysis, billed: Sequence[Code]) -> list[Finding]:
    return await repeat_visit_findings(db, note, billed) if audits_patterns(analysis) else []


def outside_ai_findings(analysis: Analysis, report: ReviewReport, text: str | None) -> list[Finding]:
    if not audits_patterns(analysis) or report.audit is None:
        return []
    found = outside_ai_finding(report.audit.outsideAiTool, text, analysis.text_revision)
    return [found] if found is not None else []


async def kept_outside_ai(db: AsyncSession, current: Analysis, derived: Analysis) -> list[Finding]:
    if not audits_patterns(derived):
        return []
    rows = await db.scalars(
        select(Suggestion).where(Suggestion.analysis_id == current.id, Suggestion.key == FINDING_KEY)
    )
    return [finding_from(row) for row in rows]
