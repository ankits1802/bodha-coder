from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Actor
from app.models.quality import AuditProject
from app.services.audit_log import record_access
from app.services.audit_projects import practice_projects, project_for, refuse_non_auditor
from app.services.audit_reports import (
    AuditFigures,
    audit_figures,
    audit_visits,
    minutes_left,
    project_flags,
    project_view,
)
from app.services.estimates import money
from app.services.visit_level_shares import provider_names

__all__ = ["OPENED", "project_detail", "project_list", "project_summary"]

OPENED = "opened bulk audit project"


async def project_list(db: AsyncSession, actor: Actor) -> dict[str, Any]:
    refuse_non_auditor(actor)
    names = await provider_names(db, actor.practice_id)
    counted = [
        (project, audit_figures(await audit_visits(db, project)))
        for project in await practice_projects(db, actor.practice_id)
    ]
    return {
        "projects": [project_view(project, names.get(project.provider_id, ""), found) for project, found in counted],
        "totals": _totals([found for _, found in counted]),
    }


async def project_summary(db: AsyncSession, actor: Actor, project: AuditProject) -> dict[str, Any]:
    figures = audit_figures(await audit_visits(db, project))
    names = await provider_names(db, actor.practice_id)
    return project_view(project, names.get(project.provider_id, ""), figures)


async def project_detail(db: AsyncSession, actor: Actor, project_id: str) -> dict[str, Any]:
    project = await project_for(db, actor, project_id)
    visits = await audit_visits(db, project)
    figures = audit_figures(visits)
    provider_name = (await provider_names(db, actor.practice_id)).get(project.provider_id, "")
    view = {
        **project_view(project, provider_name, figures),
        "minutes_left": await minutes_left(db, project.id, figures.unread),
        "codes": sorted({visit.billed for visit in visits if visit.billed}),
        "flags": await project_flags(db, project, visits, provider_name),
    }
    record_access(db, actor, OPENED, detail=_detail(project, len(view["flags"]["seen_often"])))
    await db.commit()
    return view


def _detail(project: AuditProject, patients: int) -> str:
    return f"project {project.id}: {patients} patients seen often"


def _totals(figures: list[AuditFigures]) -> dict[str, Any]:
    return {
        "projects": len(figures),
        "read": sum(item.read for item in figures),
        "billed_higher": sum(item.billed_higher for item in figures),
        "revert": money(sum((item.revert for item in figures), Decimal(0))),
    }
