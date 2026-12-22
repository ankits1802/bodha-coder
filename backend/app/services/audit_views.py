from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Actor
from app.models import Note
from app.models.quality import AuditProject
from app.services.audit_log import record_access
from app.services.audit_projects import practice_projects, project_for, refuse_non_reviewer
from app.services.audit_reports import (
    AuditFigures,
    audit_figures,
    minutes_left,
    project_flags,
    project_view,
)
from app.services.audit_rows import VisitGroup, failure_reasons, visit_groups
from app.services.audit_scope import outside_codes_count
from app.services.estimates import money
from app.services.visit_level_shares import provider_names

__all__ = ["OPENED", "failures_view", "project_detail", "project_list", "project_summary"]

OPENED = "opened bulk audit project"


async def project_list(db: AsyncSession, actor: Actor) -> dict[str, Any]:
    refuse_non_reviewer(actor)
    names = await provider_names(db, actor.practice_id)
    projects = await practice_projects(db, actor.practice_id)
    groups = await visit_groups(db, Note.project_id.in_([project.id for project in projects])) if projects else []
    by_project: dict[str, list[VisitGroup]] = {}
    for group in groups:
        by_project.setdefault(group.project_id, []).append(group)
    counted = [(project, audit_figures(by_project.get(project.id, []))) for project in projects]
    return {
        "projects": [project_view(project, names.get(project.provider_id, ""), found) for project, found in counted],
        "totals": _totals([found for _, found in counted]),
    }


async def project_summary(db: AsyncSession, actor: Actor, project: AuditProject) -> dict[str, Any]:
    figures = audit_figures(await visit_groups(db, Note.project_id == project.id))
    names = await provider_names(db, actor.practice_id)
    return project_view(project, names.get(project.provider_id, ""), figures)


async def project_detail(db: AsyncSession, actor: Actor, project_id: str) -> dict[str, Any]:
    project = await project_for(db, actor, project_id)
    groups = await visit_groups(db, Note.project_id == project.id)
    figures = audit_figures(groups)
    provider_name = (await provider_names(db, actor.practice_id)).get(project.provider_id, "")
    view = {
        **project_view(project, provider_name, figures),
        "minutes_left": await minutes_left(db, project.id, figures.unread),
        "codes": sorted({group.billed for group in groups if group.billed}),
        "failures": failures_view(await failure_reasons(db, project.id) if figures.failed else []),
        "outside_codes": await outside_codes_count(db, project.id),
        "flags": await project_flags(db, project, provider_name),
    }
    often = view["flags"]["seen_often"]
    seen = [note["id"] for item in often for note in item["notes"]]
    record_access(db, actor, OPENED, detail=_detail(project, len(often)), seen=seen)
    await db.commit()
    return view


def failures_view(reasons: list[tuple[str, int]]) -> list[dict[str, Any]]:
    return [{"reason": reason, "notes": notes} for reason, notes in reasons]


def _detail(project: AuditProject, patients: int) -> str:
    return f"project {project.id}: {patients} patients seen often"


def _totals(figures: list[AuditFigures]) -> dict[str, Any]:
    return {
        "projects": len(figures),
        "read": sum(item.read for item in figures),
        "billed_higher": sum(item.billed_higher for item in figures),
        "revert": money(sum((item.revert for item in figures), Decimal(0))),
    }
