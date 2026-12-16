from __future__ import annotations

from dataclasses import replace
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query

from app.api.bodies import QueueViewBody
from app.api.folder_params import FolderDays
from app.api.responses.base import ExactRoute, Lane
from app.api.responses.work import (
    ComplianceList,
    FlaggedNotes,
    LaneReason,
    LevelGroup,
    QueueBatch,
    QueueFolders,
    QueuePage,
    QueueSort,
    QueueViews,
    SavedView,
    SearchResults,
    TodayFigures,
    TodaySummary,
)
from app.api.search_bodies import TextSearchBody
from app.core.calendar import month_of, today_in
from app.core.deps import Actor, Db, require
from app.core.plurals import counted
from app.core.roles import APPROVERS, COMPLIANCE, NOTE_READERS, STAFF_ROLES
from app.models import utcnow
from app.services import (
    audit_projects,
    provider_month,
    queue_batches,
    queue_folders,
    queue_views,
    today_figures,
    worklists,
)
from app.services.audit_log import record_access
from app.services.search import SEARCH_LIMIT, search_notes
from app.services.visit_folders import MONTH, FolderKind
from app.services.worklists import ASSIGNED_PATTERN, DUE_SORT, LANE_NAMES, QueueFilter

router = APIRouter(tags=["work"], route_class=ExactRoute)
ALL_LANES = "All lanes"
Reader = Annotated[Actor, Depends(require(*NOTE_READERS))]
BatchId = Annotated[str | None, Query(max_length=36)]


def _listing_words(lane: str | None, project_id: str | None, count: int) -> str:
    scope = f" in project {project_id}" if project_id else ""
    return f"{LANE_NAMES.get(lane or '', ALL_LANES)}{scope}, {counted(count, 'row')}"


@router.get("/today", response_model=TodaySummary)
async def today(db: Db, actor: Annotated[Actor, Depends(require(*STAFF_ROLES))]) -> dict[str, Any]:
    summary = await worklists.today(db, actor.practice_id, actor.zone)
    if actor.role == "viewer":
        summary["next_up"] = []
    return summary


@router.get("/today/figures", response_model=TodayFigures)
async def figures(db: Db, actor: Annotated[Actor, Depends(require(*APPROVERS))]) -> dict[str, Any]:
    return await today_figures.today_figures(db, actor, now=utcnow())


async def queue_filter(
    *,
    actor: Reader,
    lane: Lane | None = None,
    reason: LaneReason | None = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    provider_id: str | None = None,
    group: LevelGroup | None = None,
    assigned: Annotated[str | None, Query(pattern=ASSIGNED_PATTERN)] = None,
    overdue: bool = False,
    long_wait: bool = False,
    sort: QueueSort = DUE_SORT,
    project_id: Annotated[str | None, Query(max_length=36)] = None,
) -> QueueFilter:
    return QueueFilter(
        lane=lane,
        reason=reason,
        search=search,
        provider_id=provider_id,
        group=group,
        assigned=actor.user.id if assigned == "me" else assigned,
        overdue=overdue,
        long_wait=long_wait,
        sort=sort,
        project_id=project_id,
    )


Wanted = Annotated[QueueFilter, Depends(queue_filter)]


@router.get("/notes", response_model=QueuePage)
async def queue(
    *,
    db: Db,
    actor: Reader,
    wanted: Wanted,
    days: FolderDays,
    batch: BatchId = None,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, Any]:
    project = await audit_projects.project_to_review(db, actor, wanted.project_id) if wanted.project_id else None
    query = worklists.queue_query(actor.practice_id, replace(wanted, batch=batch, service_days=days))
    rows = await worklists.queue_rows(db, query, offset=offset)
    record_access(db, actor, "listed notes", detail=_listing_words(wanted.lane, wanted.project_id, len(rows)))
    await db.commit()
    total = await worklists.count_of(db, query)
    counts = await worklists.queue_counts(db, actor.practice_id, project_id=wanted.project_id)
    reference = {"id": project.id, "name": project.name} if project else None
    return {"items": rows, "total": total, **counts, "project": reference}


@router.get("/notes/batches", response_model=list[QueueBatch])
async def batches(db: Db, actor: Reader, wanted: Wanted) -> list[dict[str, Any]]:
    if wanted.project_id:
        await audit_projects.project_to_review(db, actor, wanted.project_id)
    return await queue_batches.queue_batches(db, actor, wanted)


@router.get("/notes/folders", response_model=QueueFolders)
async def folders(
    db: Db, actor: Reader, wanted: Wanted, batch: BatchId = None, by: FolderKind = MONTH
) -> dict[str, Any]:
    if wanted.project_id:
        await audit_projects.project_to_review(db, actor, wanted.project_id)
    return {"folders": await queue_folders.queue_folders(db, actor, replace(wanted, batch=batch), by)}


@router.get("/queue-views", response_model=QueueViews)
async def views(db: Db, actor: Reader) -> dict[str, Any]:
    return await queue_views.queue_views(db, actor)


@router.post("/queue-views", response_model=SavedView)
async def save_view(body: QueueViewBody, db: Db, actor: Reader) -> dict[str, Any]:
    return await queue_views.save_view(db, actor, body.name, body.filters.model_dump())


@router.delete("/queue-views/{view_id}", status_code=204)
async def delete_view(view_id: str, db: Db, actor: Reader) -> None:
    await queue_views.delete_view(db, actor, view_id)


@router.post("/search", response_model=SearchResults)
async def find_notes(body: TextSearchBody, db: Db, actor: Reader) -> dict[str, Any]:
    return {"items": await search_notes(db, actor, body.q), "limit": SEARCH_LIMIT}


@router.get("/compliance", response_model=ComplianceList)
async def compliance(db: Db, actor: Annotated[Actor, Depends(require(*COMPLIANCE))]) -> dict[str, Any]:
    query = worklists.queue_query(actor.practice_id, QueueFilter(lane="compliance"))
    rows = await worklists.queue_rows(db, query, offset=0)
    names = await worklists.user_names(db, {row["flagged_by"] for row in rows if row["flagged_by"]})
    for row in rows:
        row["flagged_by_name"] = names.get(row["flagged_by"] or "")
    record_access(db, actor, "listed compliance notes", detail=counted(len(rows), "row"))
    await db.commit()
    return {"items": rows, "patterns": await worklists.compliance_patterns(db, actor.practice_id)}


@router.get("/compliance/providers/{provider_id}/flagged", response_model=FlaggedNotes)
async def flagged_notes(
    provider_id: str, db: Db, actor: Annotated[Actor, Depends(require(*COMPLIANCE))], month: str | None = None
) -> dict[str, Any]:
    chosen = month or month_of(today_in(actor.zone))
    found = await provider_month.flagged_notes(db, actor.practice_id, provider_id, chosen)
    record_access(db, actor, "listed flagged notes", detail=f"{counted(len(found['items']), 'row')} in {chosen}")
    await db.commit()
    return found
