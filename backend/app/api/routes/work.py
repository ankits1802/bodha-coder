from __future__ import annotations

from dataclasses import replace
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query

from app.api.bodies import QueueViewBody
from app.api.folder_params import FolderDays, folder_days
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
from app.api.search_bodies import (
    TEXT_FREE,
    QueueFolderSearchBody,
    QueuePageSearchBody,
    QueueSearchBody,
    TextSearchBody,
)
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
NEXT_UP = "Next up on Today"
Reader = Annotated[Actor, Depends(require(*NOTE_READERS))]
BatchId = Annotated[str | None, Query(max_length=36)]
SEARCHED_FIELDS = {"lane", "reason", "search", "provider_id", "group", "overdue", "long_wait", "sort", "project_id"}


def _listing_words(lane: str | None, project_id: str | None, count: int) -> str:
    scope = f" in project {project_id}" if project_id else ""
    return f"{LANE_NAMES.get(lane or '', ALL_LANES)}{scope}, {counted(count, 'row')}"


@router.get("/today", response_model=TodaySummary)
async def today(
    db: Db, actor: Annotated[Actor, Depends(require(*STAFF_ROLES))], *, notes: bool = True
) -> dict[str, Any]:
    summary = await worklists.today(db, actor.practice_id, actor.zone)
    next_up = await worklists.next_up(db, actor.practice_id) if notes and actor.role != "viewer" else []
    if next_up:
        record_access(db, actor, "listed notes", detail=NEXT_UP, seen=[row["id"] for row in next_up])
        await db.commit()
    return {**summary, "next_up": next_up}


@router.get("/today/figures", response_model=TodayFigures)
async def figures(db: Db, actor: Annotated[Actor, Depends(require(*APPROVERS))]) -> dict[str, Any]:
    return await today_figures.today_figures(db, actor, now=utcnow())


def _assignee(actor: Actor, assigned: str | None) -> str | None:
    return actor.user.id if assigned == "me" else assigned


async def queue_filter(
    *,
    actor: Reader,
    lane: Lane | None = None,
    reason: LaneReason | None = None,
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
        provider_id=provider_id,
        group=group,
        assigned=_assignee(actor, assigned),
        overdue=overdue,
        long_wait=long_wait,
        sort=sort,
        project_id=project_id,
    )


Wanted = Annotated[QueueFilter, Depends(queue_filter)]


def _searched(actor: Actor, body: QueueSearchBody) -> QueueFilter:
    return QueueFilter(**body.model_dump(include=SEARCHED_FIELDS), assigned=_assignee(actor, body.assigned))


async def _queue_page(db: Db, actor: Actor, wanted: QueueFilter, offset: int) -> dict[str, Any]:
    project = await audit_projects.project_to_review(db, actor, wanted.project_id) if wanted.project_id else None
    query = worklists.queue_query(actor.practice_id, wanted)
    rows = await worklists.queue_rows(db, query, offset=offset)
    record_access(
        db,
        actor,
        "listed notes",
        detail=_listing_words(wanted.lane, wanted.project_id, len(rows)),
        seen=[row["id"] for row in rows],
    )
    await db.commit()
    total = await worklists.count_of(db, query)
    counts = await worklists.queue_counts(db, actor.practice_id, project_id=wanted.project_id)
    reference = {"id": project.id, "name": project.name} if project else None
    return {"items": rows, "total": total, **counts, "project": reference}


async def _batches(db: Db, actor: Actor, wanted: QueueFilter) -> list[dict[str, Any]]:
    if wanted.project_id:
        await audit_projects.project_to_review(db, actor, wanted.project_id)
    return await queue_batches.queue_batches(db, actor, wanted)


async def _folders(db: Db, actor: Actor, wanted: QueueFilter, by: FolderKind) -> dict[str, Any]:
    if wanted.project_id:
        await audit_projects.project_to_review(db, actor, wanted.project_id)
    return {"folders": await queue_folders.queue_folders(db, actor, wanted, by)}


@router.get("/notes", response_model=QueuePage, dependencies=[TEXT_FREE])
async def queue(
    *,
    db: Db,
    actor: Reader,
    wanted: Wanted,
    days: FolderDays,
    batch: BatchId = None,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, Any]:
    return await _queue_page(db, actor, replace(wanted, batch=batch, service_days=days), offset)


@router.post("/notes/search", response_model=QueuePage)
async def search_queue(body: QueuePageSearchBody, db: Db, actor: Reader) -> dict[str, Any]:
    wanted = replace(_searched(actor, body), batch=body.batch, service_days=folder_days(body.folder))
    return await _queue_page(db, actor, wanted, body.offset)


@router.get("/notes/batches", response_model=list[QueueBatch], dependencies=[TEXT_FREE])
async def batches(db: Db, actor: Reader, wanted: Wanted) -> list[dict[str, Any]]:
    return await _batches(db, actor, wanted)


@router.post("/notes/batches/search", response_model=list[QueueBatch])
async def search_batches(body: QueueSearchBody, db: Db, actor: Reader) -> list[dict[str, Any]]:
    return await _batches(db, actor, _searched(actor, body))


@router.get("/notes/folders", response_model=QueueFolders, dependencies=[TEXT_FREE])
async def folders(
    db: Db, actor: Reader, wanted: Wanted, batch: BatchId = None, by: FolderKind = MONTH
) -> dict[str, Any]:
    return await _folders(db, actor, replace(wanted, batch=batch), by)


@router.post("/notes/folders/search", response_model=QueueFolders)
async def search_folders(body: QueueFolderSearchBody, db: Db, actor: Reader) -> dict[str, Any]:
    return await _folders(db, actor, replace(_searched(actor, body), batch=body.batch), body.by)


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
    record_access(
        db, actor, "listed compliance notes", detail=counted(len(rows), "row"), seen=[row["id"] for row in rows]
    )
    await db.commit()
    return {"items": rows, "patterns": await worklists.compliance_patterns(db, actor.practice_id)}


@router.get("/compliance/providers/{provider_id}/flagged", response_model=FlaggedNotes)
async def flagged_notes(
    provider_id: str, db: Db, actor: Annotated[Actor, Depends(require(*COMPLIANCE))], month: str | None = None
) -> dict[str, Any]:
    chosen = month or month_of(today_in(actor.zone))
    found = await provider_month.flagged_notes(db, actor.practice_id, provider_id, chosen)
    detail = f"{counted(len(found['items']), 'row')} in {chosen}"
    record_access(db, actor, "listed flagged notes", detail=detail, seen=[item["id"] for item in found["items"]])
    await db.commit()
    return found
