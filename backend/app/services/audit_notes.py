from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import ColumnElement, Select, Subquery, and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Actor
from app.core.plurals import counted
from app.models import Note, Suggestion
from app.models.notes import AUDITED
from app.models.quality import AuditProject, AuditRuleHit
from app.models.review_rounds import BILLED_HIGHER, BILLED_LOWER, LEVEL_CORRECT
from app.services.audit_log import record_access
from app.services.audit_projects import project_for
from app.services.audit_rows import AuditVisit, audit_rows, plan_with_values
from app.services.estimates import money
from app.services.finding import VISIT_KIND
from app.services.level_card import ABSENT, NOT_REQUIRED, PRESENT
from app.services.level_tables import NOT_MENTIONED, YES
from app.services.visit_folders import DayRange, FolderKind, folder_key, folder_view, in_days

__all__ = [
    "ALL_OUTCOMES",
    "CHECKLIST_MARKS",
    "LEVEL_ELEMENTS",
    "MISSING_MODIFIER",
    "NOTE_OUTCOMES",
    "NOTES_PAGE",
    "NoteChoice",
    "note_outcome",
    "project_folders",
    "project_notes",
    "visit_whys",
    "why_view",
]

NOTES_PAGE = 50
ALL_OUTCOMES = "all"
MISSING_MODIFIER = "missing_modifier"
OUTCOME_GROUPS = {"billed_higher": BILLED_HIGHER, "billed_lower": BILLED_LOWER, "level_correct": LEVEL_CORRECT}
NOTE_OUTCOMES = (*OUTCOME_GROUPS, ALL_OUTCOMES)
LEVEL_ELEMENTS = ("problems", "data", "risk", "time")
COMPONENTS = (PRESENT, ABSENT, NOT_REQUIRED)
CHECKLIST_MARKS = (YES, NOT_MENTIONED)
LISTED = "listed bulk audit notes"


@dataclass(frozen=True)
class NoteChoice:
    outcome: str = ALL_OUTCOMES
    code: str | None = None
    offset: int = 0
    rule: str | None = None
    folder: DayRange | None = None


async def project_notes(db: AsyncSession, actor: Actor, project_id: str, choice: NoteChoice) -> dict[str, Any]:
    project = await project_for(db, actor, project_id)
    page, total = await _page(db, _chosen(project, choice).subquery(), choice.offset)
    whys = await visit_whys(db, [visit.analysis_id for visit in page if visit.analysis_id])
    record_access(
        db,
        actor,
        LISTED,
        detail=f"project {project.id}: {counted(len(page), 'note')}",
        seen=[visit.note_id for visit in page],
    )
    await db.commit()
    return {
        "items": [_row(visit, whys.get(visit.analysis_id or "")) for visit in page],
        "total": total,
        "offset": choice.offset,
        "page_size": NOTES_PAGE,
    }


async def project_folders(
    db: AsyncSession, actor: Actor, project_id: str, choice: NoteChoice, by: FolderKind
) -> list[dict[str, Any]]:
    project = await project_for(db, actor, project_id)
    rows = _chosen(project, choice).subquery()
    folder = folder_key(rows.c.service_date, by)
    outcomes = (func.count().filter(and_(rows.c.read, rows.c.outcome == group)) for group in OUTCOME_GROUPS.values())
    await plan_with_values(db)
    found = await db.execute(select(folder, func.count(), *outcomes).group_by(folder).order_by(folder.desc()))
    return [_folder_row(start, by, figures) for start, *figures in found.tuples()]


def why_view(reasoning: str, detail: dict[str, Any]) -> dict[str, Any]:
    minutes = detail.get("time_minutes")
    return {
        "reasoning": reasoning,
        "mdm_level": _text(detail.get("mdm_level")),
        "basis": _text(detail.get("basis")),
        "time_minutes": minutes if isinstance(minutes, int) and not isinstance(minutes, bool) else None,
        "levels": [level for item in detail.get("levels") or [] if (level := _level(item)) is not None],
        "recommendation": _text(detail.get("recommendation")),
        "checklist": [line for item in detail.get("checklist") or [] if (line := _checklist_line(item)) is not None],
    }


def note_outcome(visit: AuditVisit) -> str | None:
    if not visit.read:
        return None
    if visit.outcome == LEVEL_CORRECT and visit.modifier_missing:
        return MISSING_MODIFIER
    return visit.outcome


async def visit_whys(db: AsyncSession, analysis_ids: Sequence[str]) -> dict[str, dict[str, Any]]:
    if not analysis_ids:
        return {}
    rows = await db.execute(
        select(Suggestion.analysis_id, Suggestion.reasoning, Suggestion.detail).where(
            Suggestion.analysis_id.in_(analysis_ids), Suggestion.kind == VISIT_KIND
        )
    )
    return {analysis_id: why_view(reasoning, dict(detail)) for analysis_id, reasoning, detail in rows.tuples()}


async def _page(db: AsyncSession, chosen: Subquery, offset: int) -> tuple[list[AuditVisit], int]:
    await plan_with_values(db)
    found = await db.execute(
        select(*(chosen.c[name] for name in AuditVisit.__dataclass_fields__), func.count().over())
        .order_by(chosen.c.service_date, chosen.c.patient_name, chosen.c.note_id)
        .offset(offset)
        .limit(NOTES_PAGE)
    )
    rows = [tuple(row) for row in found.tuples()]
    if rows:
        return [AuditVisit(*row[:-1]) for row in rows], rows[0][-1]
    if offset == 0:
        return [], 0
    return [], await db.scalar(select(func.count()).select_from(chosen)) or 0


def _chosen(project: AuditProject, choice: NoteChoice) -> Select[tuple[object, ...]]:
    days = () if choice.folder is None else (in_days(Note.service_date, choice.folder),)
    rows = audit_rows(Note.project_id == project.id, *days).subquery()
    conditions: list[ColumnElement[bool]] = []
    group = OUTCOME_GROUPS.get(choice.outcome)
    if group is not None:
        conditions.append(and_(rows.c.read, rows.c.outcome == group))
    if choice.code is not None:
        conditions.append(rows.c.billed == choice.code)
    if choice.rule is not None:
        hits = select(AuditRuleHit.note_id).where(
            AuditRuleHit.project_id == project.id, AuditRuleHit.rule_id == choice.rule
        )
        conditions.append(rows.c.note_id.in_(hits))
    return select(rows).where(*conditions)


def _folder_row(start: date, by: FolderKind, figures: Sequence[int]) -> dict[str, Any]:
    total, *outcomes = figures
    return {**folder_view(start, by), "total": total, **dict(zip(OUTCOME_GROUPS, outcomes, strict=True))}


def _row(visit: AuditVisit, why: dict[str, Any] | None) -> dict[str, Any]:
    difference = visit.difference()
    return {
        "id": visit.note_id,
        "service_date": visit.service_date.isoformat(),
        "patient_name": visit.patient_name,
        "file_name": visit.file_name,
        "status": visit.status,
        "level_group": visit.level_group if visit.read else None,
        "outcome": note_outcome(visit),
        "billed": visit.billed,
        "bodha": visit.bodha,
        "audited": visit.status == AUDITED,
        "audited_level": visit.audited,
        "coder": visit.coder,
        "difference": None if difference is None else money(difference),
        "why": why,
    }


def _level(item: Any) -> dict[str, Any] | None:
    if not isinstance(item, dict) or item.get("element") not in LEVEL_ELEMENTS:
        return None
    met = item.get("met")
    component = item.get("component")
    return {
        "element": item["element"],
        "needed": _figure(item.get("needed")),
        "shown": _figure(item.get("shown")),
        "met": met if isinstance(met, bool) else None,
        "component": component if component in COMPONENTS else None,
    }


def _checklist_line(item: Any) -> dict[str, str] | None:
    if not isinstance(item, dict) or item.get("mark") not in CHECKLIST_MARKS or not _text(item.get("item")):
        return None
    return {"table": _text(item.get("table")) or "", "item": item["item"], "mark": item["mark"]}


def _figure(value: Any) -> str | int | None:
    if isinstance(value, bool):
        return None
    return value if isinstance(value, str | int) else None


def _text(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None
