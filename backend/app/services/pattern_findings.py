from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.codes.billing_codes import Code
from app.models import Analysis, Note
from app.services.copied_text import copied_text_findings, mark_crossings
from app.services.finding import Finding
from app.services.repeat_visits import repeat_visit_findings

__all__ = ["AUDIT_SECTION", "audits_patterns", "pattern_findings", "repeat_findings"]

AUDIT_SECTION = "audit"


def audits_patterns(analysis: Analysis) -> bool:
    return AUDIT_SECTION in analysis.context.get("sections", ())


async def pattern_findings(
    db: AsyncSession, note: Note, analysis: Analysis, billed: Sequence[Code], *, at: datetime
) -> list[Finding]:
    if not audits_patterns(analysis):
        await mark_crossings(db, note.id, at=at)
        return []
    return [*await copied_text_findings(db, note, at=at), *await repeat_visit_findings(db, note, billed)]


async def repeat_findings(db: AsyncSession, note: Note, analysis: Analysis, billed: Sequence[Code]) -> list[Finding]:
    return await repeat_visit_findings(db, note, billed) if audits_patterns(analysis) else []
