from __future__ import annotations

from dataclasses import asdict
from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, File, Query, UploadFile
from fastapi.responses import Response
from pydantic import Field, StringConstraints

from app.api.bodies import Body
from app.api.body_limits import ONE_FILE_FORM
from app.api.folder_params import FolderDays
from app.api.responses.audits import (
    AuditNotePage,
    AuditProject,
    AuditProjectDetail,
    AuditProjectReview,
    AuditProjects,
    CoderImport,
    ProjectFolders,
    VisitLevelShares,
)
from app.api.responses.base import ExactRoute, attachment, file_download
from app.core.deps import Actor, Db, require
from app.core.roles import AUDIT_REVIEWERS, AUDITORS, VISIT_LEVEL_READERS
from app.models import utcnow
from app.models.quality import AUDIT_NAME_LENGTH
from app.services import (
    audit_notes,
    audit_projects,
    audit_review,
    audit_views,
    audit_workbook,
    coder_levels,
    visit_level_shares,
)
from app.services.audit_notes import NOTE_OUTCOMES
from app.services.audit_projects import MAX_PROJECT_CODES
from app.services.visit_folders import MONTH, FolderKind

router = APIRouter(tags=["audits"], route_class=ExactRoute)
Auditor = Annotated[Actor, Depends(require(*AUDITORS))]
Reviewer = Annotated[Actor, Depends(require(*AUDIT_REVIEWERS))]
VisitLevelReader = Annotated[Actor, Depends(require(*VISIT_LEVEL_READERS))]
ProjectName = Annotated[str, StringConstraints(min_length=1, max_length=AUDIT_NAME_LENGTH)]
BilledCode = Annotated[str, StringConstraints(min_length=1, max_length=12)]
Outcome = Literal[NOTE_OUTCOMES]
CodeFilter = Annotated[str | None, Query(max_length=12)]
RuleFilter = Annotated[str | None, Query(max_length=36)]
PERIOD_PATTERN = "^(" + "|".join(visit_level_shares.PERIOD_KINDS) + ")$"
CODER_FILE_BYTES = coder_levels.CODER_FILE_BYTES
FORM_ENVELOPE_BYTES = 64 * 1024


class AuditProjectBody(Body):
    name: ProjectName
    provider_id: str = Field(max_length=36)
    starts_on: date
    ends_on: date
    billed_codes: list[BilledCode] | None = Field(default=None, max_length=MAX_PROJECT_CODES)


@router.get("/audits", response_model=AuditProjects)
async def projects(db: Db, actor: Reviewer) -> dict[str, Any]:
    return await audit_views.project_list(db, actor)


@router.post("/audits", response_model=AuditProject)
async def create(body: AuditProjectBody, db: Db, actor: Auditor) -> dict[str, Any]:
    codes = tuple(body.billed_codes) if body.billed_codes is not None else None
    draft = audit_projects.ProjectDraft(body.name, body.provider_id, body.starts_on, body.ends_on, codes)
    project = await audit_projects.create_project(db, actor, draft)
    return await audit_views.project_summary(db, actor, project)


@router.get("/audits/{project_id}", response_model=AuditProjectDetail)
async def project(project_id: str, db: Db, actor: Auditor) -> dict[str, Any]:
    return await audit_views.project_detail(db, actor, project_id)


@router.get("/audits/{project_id}/review", response_model=AuditProjectReview)
async def review(project_id: str, db: Db, actor: Reviewer) -> dict[str, Any]:
    return await audit_review.project_review(db, actor, project_id)


@router.post("/audits/{project_id}/close", response_model=AuditProject)
async def close(project_id: str, db: Db, actor: Auditor) -> dict[str, Any]:
    closed = await audit_projects.close_project(db, actor, project_id)
    return await audit_views.project_summary(db, actor, closed)


@router.get("/audits/{project_id}/notes", response_model=AuditNotePage)
async def notes(
    project_id: str,
    db: Db,
    actor: Auditor,
    *,
    days: FolderDays,
    outcome: Outcome = audit_notes.ALL_OUTCOMES,
    code: CodeFilter = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    rule: RuleFilter = None,
) -> dict[str, Any]:
    choice = audit_notes.NoteChoice(outcome, code, offset, rule, days)
    return await audit_notes.project_notes(db, actor, project_id, choice)


@router.get("/audits/{project_id}/notes/folders", response_model=ProjectFolders)
async def note_folders(
    project_id: str,
    db: Db,
    actor: Auditor,
    *,
    outcome: Outcome = audit_notes.ALL_OUTCOMES,
    code: CodeFilter = None,
    rule: RuleFilter = None,
    by: FolderKind = MONTH,
) -> dict[str, Any]:
    choice = audit_notes.NoteChoice(outcome, code, 0, rule)
    return {"folders": await audit_notes.project_folders(db, actor, project_id, choice, by)}


@router.get("/audits/{project_id}/report", **file_download("text/csv"))
async def report(project_id: str, db: Db, actor: Auditor) -> Response:
    content = await audit_workbook.report_csv(db, actor, project_id)
    name = f"bodha-audit-{project_id[:8]}-{utcnow():%Y%m%d-%H%M}.csv"
    return attachment(content.encode(), "text/csv", name)


@router.post(
    "/audits/{project_id}/coder-levels",
    response_model=CoderImport,
    form_limits=ONE_FILE_FORM,
    max_body_size=CODER_FILE_BYTES + FORM_ENVELOPE_BYTES,
)
async def import_coder_levels(
    project_id: str, db: Db, actor: Auditor, file: Annotated[UploadFile, File()]
) -> dict[str, Any]:
    data = await file.read(CODER_FILE_BYTES + 1)
    return asdict(await coder_levels.import_coder_levels(db, actor, project_id, data))


@router.get("/insights/visit-levels", response_model=VisitLevelShares)
async def visit_levels(
    db: Db,
    actor: VisitLevelReader,
    period: Annotated[str, Query(pattern=PERIOD_PATTERN)] = visit_level_shares.QUARTER,
    value: Annotated[str | None, Query(max_length=7)] = None,
) -> dict[str, Any]:
    return await visit_level_shares.visit_level_shares(db, actor, period, value)
