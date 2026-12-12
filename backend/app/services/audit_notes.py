from __future__ import annotations

import csv
import io
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy import ColumnElement, Select, and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Actor
from app.models import Note, Suggestion
from app.models.quality import AuditProject
from app.models.review_rounds import BILLED_HIGHER, BILLED_LOWER, LEVEL_CORRECT
from app.services.audit_log import record_access
from app.services.audit_projects import project_for
from app.services.audit_reports import AuditFigures, audit_figures
from app.services.audit_rows import AuditVisit, audit_rows, audit_visits, failure_reasons, visit_groups
from app.services.billing import safe_cell
from app.services.estimates import money
from app.services.finding import VISIT_KIND
from app.services.visit_level_shares import provider_names

__all__ = [
    "ALL_OUTCOMES",
    "NOTE_OUTCOMES",
    "NOTES_PAGE",
    "REPORT_COLUMNS",
    "NoteChoice",
    "project_notes",
    "report_cell",
    "report_csv",
    "why_view",
]

NOTES_PAGE = 50
ALL_OUTCOMES = "all"
OUTCOME_GROUPS = {"billed_higher": BILLED_HIGHER, "billed_lower": BILLED_LOWER, "level_correct": LEVEL_CORRECT}
NOTE_OUTCOMES = (*OUTCOME_GROUPS, ALL_OUTCOMES)
LEVEL_ELEMENTS = ("problems", "data", "risk", "time")
REPORT_COLUMNS = (
    "date_of_service",
    "patient",
    "billed_level",
    "bodha_level",
    "coder_level",
    "difference_usd",
    "link_id",
)
LISTED, EXPORTED = "listed bulk audit notes", "exported bulk audit report"
EVERY_VISIT = "every visit"
CENT = Decimal("0.01")


@dataclass(frozen=True)
class NoteChoice:
    outcome: str = ALL_OUTCOMES
    code: str | None = None
    offset: int = 0


async def project_notes(db: AsyncSession, actor: Actor, project_id: str, choice: NoteChoice) -> dict[str, Any]:
    project = await project_for(db, actor, project_id)
    chosen = _chosen(project, choice).subquery()
    total = await db.scalar(select(func.count()).select_from(chosen)) or 0
    found = await db.execute(
        select(*(chosen.c[name] for name in AuditVisit.__dataclass_fields__))
        .order_by(chosen.c.service_date, chosen.c.patient_name, chosen.c.note_id)
        .offset(choice.offset)
        .limit(NOTES_PAGE)
    )
    page = [AuditVisit(*row) for row in found.tuples()]
    whys = await _whys(db, [visit.analysis_id for visit in page if visit.analysis_id])
    record_access(db, actor, LISTED, detail=f"project {project.id}: {len(page)} notes")
    await db.commit()
    return {
        "items": [_row(visit, whys.get(visit.analysis_id or "")) for visit in page],
        "total": total,
        "offset": choice.offset,
        "page_size": NOTES_PAGE,
    }


def why_view(reasoning: str, detail: dict[str, Any]) -> dict[str, Any]:
    minutes = detail.get("time_minutes")
    return {
        "reasoning": reasoning,
        "mdm_level": _text(detail.get("mdm_level")),
        "basis": _text(detail.get("basis")),
        "time_minutes": minutes if isinstance(minutes, int) and not isinstance(minutes, bool) else None,
        "levels": [level for item in detail.get("levels") or [] if (level := _level(item)) is not None],
    }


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
    writer.writerows([[report_cell(value) for value in _report_row(visit)] for visit in visits])
    record_access(db, actor, EXPORTED, detail=f"project {project.id}: {len(visits)} notes")
    await db.commit()
    return buffer.getvalue()


def report_cell(value: object) -> object:
    if isinstance(value, int | Decimal) and not isinstance(value, bool):
        return value
    return safe_cell(value)


def _chosen(project: AuditProject, choice: NoteChoice) -> Select[tuple[object, ...]]:
    rows = audit_rows(Note.project_id == project.id).subquery()
    conditions: list[ColumnElement[bool]] = []
    group = OUTCOME_GROUPS.get(choice.outcome)
    if group is not None:
        conditions.append(and_(rows.c.read, rows.c.level_group == group))
    if choice.code is not None:
        conditions.append(rows.c.billed == choice.code)
    return select(rows).where(*conditions)


def _summary(project: AuditProject, provider: str, figures: AuditFigures) -> list[list[object]]:
    return [
        ["summary", "project", project.name],
        ["summary", "provider", provider],
        ["summary", "dates_of_service", f"{project.starts_on.isoformat()} to {project.ends_on.isoformat()}"],
        ["summary", "billed_codes", ", ".join(project.billed_codes) if project.billed_codes else EVERY_VISIT],
        ["summary", "notes", figures.total],
        ["summary", "notes_read", figures.read],
        ["summary", "notes_failed", figures.failed],
        ["summary", "notes_to_read", figures.unread],
        ["summary", "level_correct", figures.level_correct],
        ["summary", "billed_higher", figures.billed_higher],
        ["summary", "billed_lower", figures.billed_lower],
        ["summary", "claims_to_revert_usd", figures.revert.quantize(CENT)],
        ["summary", "claims_not_priced", figures.unpriced],
        ["summary", "coder_levels_compared", figures.compared],
        ["summary", "coder_levels_agreeing", figures.agreed],
    ]


def _report_row(visit: AuditVisit) -> list[object]:
    difference = visit.difference()
    return [
        visit.service_date.isoformat(),
        visit.patient_name,
        visit.billed,
        visit.bodha,
        visit.coder,
        None if difference is None else difference.quantize(CENT),
        visit.note_id,
    ]


def _row(visit: AuditVisit, why: dict[str, Any] | None) -> dict[str, Any]:
    difference = visit.difference()
    return {
        "id": visit.note_id,
        "service_date": visit.service_date.isoformat(),
        "patient_name": visit.patient_name,
        "file_name": visit.file_name,
        "status": visit.status,
        "level_group": visit.level_group if visit.read else None,
        "billed": visit.billed,
        "bodha": visit.bodha,
        "coder": visit.coder,
        "difference": None if difference is None else money(difference),
        "why": why,
    }


async def _whys(db: AsyncSession, analysis_ids: Sequence[str]) -> dict[str, dict[str, Any]]:
    if not analysis_ids:
        return {}
    rows = await db.execute(
        select(Suggestion.analysis_id, Suggestion.reasoning, Suggestion.detail).where(
            Suggestion.analysis_id.in_(analysis_ids), Suggestion.kind == VISIT_KIND
        )
    )
    return {analysis_id: why_view(reasoning, dict(detail)) for analysis_id, reasoning, detail in rows.tuples()}


def _level(item: Any) -> dict[str, Any] | None:
    if not isinstance(item, dict) or item.get("element") not in LEVEL_ELEMENTS:
        return None
    met = item.get("met")
    return {
        "element": item["element"],
        "needed": _figure(item.get("needed")),
        "shown": _figure(item.get("shown")),
        "met": met if isinstance(met, bool) else None,
    }


def _figure(value: Any) -> str | int | None:
    if isinstance(value, bool):
        return None
    return value if isinstance(value, str | int) else None


def _text(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None
