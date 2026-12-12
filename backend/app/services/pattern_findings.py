from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.pdf_text import read_pdf_pages
from app.codes.billing_codes import Code
from app.models import Analysis, Note, Suggestion
from app.services.copied_text import copied_text_findings, mark_crossings
from app.services.finding import Finding
from app.services.outside_ai import FINDING_KEY, outside_ai_finding, read_draft_signs
from app.services.passage_index import document_text
from app.services.placement import finding_from
from app.services.repeat_visits import repeat_visit_findings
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


async def outside_ai_findings(db: AsyncSession, note: Note, analysis: Analysis, pdf: bytes) -> list[Finding]:
    if not audits_patterns(analysis):
        return []
    text = await document_text(db, note.id)
    if text is None:
        return []
    document = read_pdf_pages(pdf)
    pages = document.pages if document.has_text_layer else (text.text,)
    found = outside_ai_finding(read_draft_signs(pages, document.info), text.revision)
    return [found] if found is not None else []


async def kept_outside_ai(db: AsyncSession, current: Analysis, derived: Analysis) -> list[Finding]:
    if not audits_patterns(derived):
        return []
    rows = await db.scalars(
        select(Suggestion).where(Suggestion.analysis_id == current.id, Suggestion.key == FINDING_KEY)
    )
    return [finding_from(row) for row in rows]
