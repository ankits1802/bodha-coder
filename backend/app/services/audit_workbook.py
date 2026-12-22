from __future__ import annotations

import csv
import io
from collections.abc import Mapping, Sequence
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Actor
from app.core.plurals import counted
from app.models import Note
from app.models.notes import AUDITED
from app.models.quality import AuditProject
from app.models.review_rounds import BILLED_HIGHER, BILLED_LOWER, LEVEL_CORRECT
from app.services.audit_log import record_access
from app.services.audit_notes import MISSING_MODIFIER, note_outcome, visit_whys
from app.services.audit_projects import project_for
from app.services.audit_reports import AuditFigures, audit_figures
from app.services.audit_rows import AuditVisit, audit_visits, failure_reasons, visit_groups
from app.services.billing import safe_cell
from app.services.level_card import ABSENT, NOT_REQUIRED, PRESENT
from app.services.level_tables import NOT_MENTIONED, YES
from app.services.visit_level_shares import provider_names

__all__ = [
    "COMPONENT_TEXT",
    "REPORT_COLUMNS",
    "STATUS_TEXT",
    "TABLE_ELEMENTS",
    "audited_level_text",
    "checklist_text",
    "report_cell",
    "report_csv",
    "report_row",
    "status_text",
]

REPORT_COLUMNS = (
    "Date of service",
    "Patient",
    "Table A",
    "Table B",
    "Table C",
    "CPT coded",
    "Status",
    "Audited level",
    "Bodha level",
    "Coder level",
    "Difference (USD)",
    "Comments",
    "Specific comments",
    "Note id",
)
TABLE_ELEMENTS = ("problems", "data", "risk")
COMPONENT_TEXT = {
    PRESENT: "Required component present",
    ABSENT: "Required component absent",
    NOT_REQUIRED: "Not required",
}
STATUS_TEXT = {
    LEVEL_CORRECT: "Level correct",
    BILLED_HIGHER: "Billed higher",
    BILLED_LOWER: "Billed lower",
    MISSING_MODIFIER: "Missing modifier",
}
NOT_READ = "Not read"
UNLEVELLED = "Visit level not confirmed"
NOT_YET_AUDITED = "{code} (not yet audited)"
NO_VISIT_CODE = "No visit code"
MARK_TEXT = {YES: "Yes", NOT_MENTIONED: "Not mentioned"}
LINE_JOIN = "; "
EXPORTED = "exported bulk audit report"
EVERY_VISIT = "every visit"
CENT = Decimal("0.01")
PERCENT_PLACES = Decimal("0.1")
WHY_CHUNK = 500


async def report_csv(db: AsyncSession, actor: Actor, project_id: str) -> str:
    project = await project_for(db, actor, project_id)
    visits = await audit_visits(db, Note.project_id == project.id)
    figures = audit_figures(await visit_groups(db, Note.project_id == project.id))
    failures = await failure_reasons(db, project.id) if figures.failed else []
    provider = (await provider_names(db, actor.practice_id)).get(project.provider_id, "")
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    summary = [*_summary(project, provider, figures), *(["summary", "failed_because", *item] for item in failures)]
    writer.writerows([[report_cell(value) for value in row] for row in summary])
    writer.writerow([])
    writer.writerow(REPORT_COLUMNS)
    for start in range(0, len(visits), WHY_CHUNK):
        chunk = visits[start : start + WHY_CHUNK]
        whys = await visit_whys(db, [visit.analysis_id for visit in chunk if visit.analysis_id])
        writer.writerows([[report_cell(value) for value in report_row(visit, whys)] for visit in chunk])
    detail = f"project {project.id}: {counted(len(visits), 'note')}"
    record_access(db, actor, EXPORTED, detail=detail, seen=[visit.note_id for visit in visits])
    await db.commit()
    return buffer.getvalue()


def report_cell(value: object) -> object:
    if isinstance(value, int | Decimal) and not isinstance(value, bool):
        return value
    return safe_cell(value)


def report_row(visit: AuditVisit, whys: Mapping[str, dict[str, Any]]) -> list[object]:
    why = whys.get(visit.analysis_id or "") or {}
    components = {level["element"]: level.get("component") for level in why.get("levels", [])}
    difference = visit.difference()
    return [
        visit.service_date.isoformat(),
        visit.patient_name,
        *(COMPONENT_TEXT.get(components.get(element) or "") for element in TABLE_ELEMENTS),
        visit.billed,
        status_text(visit),
        audited_level_text(visit),
        visit.bodha,
        visit.coder,
        None if difference is None else difference.quantize(CENT),
        why.get("recommendation"),
        checklist_text(why.get("checklist", [])),
        visit.note_id,
    ]


def status_text(visit: AuditVisit) -> str:
    if not visit.read:
        return NOT_READ
    outcome = note_outcome(visit)
    return STATUS_TEXT[outcome] if outcome else UNLEVELLED


def audited_level_text(visit: AuditVisit) -> str | None:
    if visit.status == AUDITED:
        return visit.audited or NO_VISIT_CODE
    return NOT_YET_AUDITED.format(code=visit.bodha) if visit.bodha else None


def checklist_text(lines: Sequence[Mapping[str, str]]) -> str | None:
    found = [f"{line['item']} – {MARK_TEXT[line['mark']]}" for line in lines if line.get("mark") in MARK_TEXT]
    return LINE_JOIN.join(found) or None


def _percent(part: int, whole: int) -> Decimal | None:
    if whole == 0:
        return None
    return (Decimal(part) * 100 / whole).quantize(PERCENT_PLACES)


def _summary(project: AuditProject, provider: str, figures: AuditFigures) -> list[list[object]]:
    levelled = figures.level_correct + figures.billed_higher + figures.billed_lower
    return [
        ["summary", "project", project.name],
        ["summary", "provider", provider],
        ["summary", "dates_of_service", f"{project.starts_on.isoformat()} to {project.ends_on.isoformat()}"],
        ["summary", "billed_codes", ", ".join(project.billed_codes) if project.billed_codes else EVERY_VISIT],
        ["summary", "notes", figures.total],
        ["summary", "notes_read", figures.read],
        ["summary", "notes_audited", figures.audited],
        ["summary", "notes_failed", figures.failed],
        ["summary", "notes_to_read", figures.unread],
        ["summary", "level_correct", figures.level_correct],
        ["summary", "level_correct_percent", _percent(figures.level_correct, levelled)],
        ["summary", "billed_higher", figures.billed_higher],
        ["summary", "billed_lower", figures.billed_lower],
        ["summary", "claims_to_revert_usd", figures.revert.quantize(CENT)],
        ["summary", "claims_not_priced", figures.unpriced],
        ["summary", "coder_levels_compared", figures.compared],
        ["summary", "coder_levels_agreeing", figures.agreed],
    ]
