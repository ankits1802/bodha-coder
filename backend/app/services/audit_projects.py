from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.codes.billing_codes import Code, parse_code_list
from app.core.deps import Actor
from app.core.errors import Forbidden, Invalid, NotFound, ProjectClosed
from app.core.roles import AUDIT_REVIEWERS, AUDITORS
from app.models import Provider, utcnow
from app.models.quality import AUDIT_CLOSED, AUDIT_NAME_LENGTH, AUDIT_OPEN, AuditProject
from app.services.audit_log import record_access
from app.services.preset_copies import copy_presets_into_project
from app.services.rule_answers import cancel_queued_checks
from app.services.rule_copies import copy_into_project

__all__ = [
    "CLOSED_PROJECT",
    "MAX_PROJECT_CODES",
    "NO_PROJECT",
    "ProjectDraft",
    "billed_in_scope",
    "checked_codes",
    "close_project",
    "create_project",
    "held_open",
    "hold_project_open",
    "may_be_in_scope",
    "open_project",
    "practice_projects",
    "project_for",
    "project_to_review",
    "refuse_non_auditor",
    "refuse_non_reviewer",
]

MAX_PROJECT_CODES = 20
NO_PROJECT = "project not found"
SHARED_LOCK = {"read": True}
CLOSED_PROJECT = "this project is closed; start a new project to read more notes"
NOT_AN_AUDITOR = "only an admin, a coder or compliance can run a bulk audit"
NOT_A_REVIEWER = "only an admin, a coder or compliance can review the notes of a bulk audit"
CREATED, CLOSED = "created bulk audit project", "closed bulk audit project"


@dataclass(frozen=True)
class ProjectDraft:
    name: str
    provider_id: str
    starts_on: date
    ends_on: date
    billed_codes: tuple[str, ...] | None = None


def refuse_non_auditor(actor: Actor) -> None:
    if actor.role not in AUDITORS:
        raise Forbidden(NOT_AN_AUDITOR)


def refuse_non_reviewer(actor: Actor) -> None:
    if actor.role not in AUDIT_REVIEWERS:
        raise Forbidden(NOT_A_REVIEWER)


async def create_project(db: AsyncSession, actor: Actor, draft: ProjectDraft) -> AuditProject:
    refuse_non_auditor(actor)
    name = " ".join(draft.name.split())
    if not name:
        raise Invalid("name the project")
    if draft.ends_on < draft.starts_on:
        raise Invalid("the dates of service must end on or after the day they start")
    provider = await db.get(Provider, draft.provider_id)
    if provider is None or provider.practice_id != actor.practice_id or not provider.active:
        raise NotFound("provider not found")
    project = AuditProject(
        practice_id=actor.practice_id,
        name=name[:AUDIT_NAME_LENGTH],
        provider_id=provider.id,
        starts_on=draft.starts_on,
        ends_on=draft.ends_on,
        billed_codes=checked_codes(draft.billed_codes),
        created_by=actor.user.id,
        status=AUDIT_OPEN,
    )
    db.add(project)
    await db.flush()
    await copy_into_project(db, project, actor.user.id)
    await copy_presets_into_project(db, project, actor.user.id)
    record_access(db, actor, CREATED, detail=f"project {project.id}")
    await db.commit()
    return project


def checked_codes(codes: Sequence[str] | None) -> list[str] | None:
    if codes is None:
        return None
    parsed = parse_code_list(", ".join(codes))
    if parsed.invalid:
        raise Invalid(f"not valid codes: {', '.join(parsed.invalid)}")
    if any(code.type != "CPT" for code in parsed.codes):
        raise Invalid("choose billed CPT or HCPCS codes, not diagnoses")
    found = list(dict.fromkeys(code.code for code in parsed.codes))
    if not found:
        raise Invalid("choose at least one billed code, or every visit")
    if len(found) > MAX_PROJECT_CODES:
        raise Invalid(f"choose at most {MAX_PROJECT_CODES} billed codes")
    return found


async def project_for(db: AsyncSession, actor: Actor, project_id: str, *, locked: bool = False) -> AuditProject:
    refuse_non_auditor(actor)
    return await _practice_project(db, actor, project_id, lock=locked)


async def project_to_review(db: AsyncSession, actor: Actor, project_id: str) -> AuditProject:
    refuse_non_reviewer(actor)
    return await _practice_project(db, actor, project_id, lock=False)


async def open_project(db: AsyncSession, actor: Actor, project_id: str, *, held: bool = False) -> AuditProject:
    refuse_non_auditor(actor)
    project = await _practice_project(db, actor, project_id, lock=SHARED_LOCK if held else False)
    if project.status != AUDIT_OPEN:
        raise ProjectClosed(CLOSED_PROJECT)
    return project


async def close_project(db: AsyncSession, actor: Actor, project_id: str) -> AuditProject:
    project = await project_for(db, actor, project_id, locked=True)
    if project.status == AUDIT_CLOSED:
        return project
    project.status, project.closed_at, project.closed_by = AUDIT_CLOSED, utcnow(), actor.user.id
    await cancel_queued_checks(db, project.id)
    record_access(db, actor, CLOSED, detail=f"project {project.id}")
    await db.commit()
    return project


async def held_open(db: AsyncSession, project_id: str) -> bool:
    query = select(AuditProject.status).where(AuditProject.id == project_id).with_for_update(read=True)
    return await db.scalar(query) == AUDIT_OPEN


async def hold_project_open(db: AsyncSession, project_id: str | None) -> None:
    if project_id is not None and not await held_open(db, project_id):
        raise ProjectClosed(CLOSED_PROJECT)


async def practice_projects(db: AsyncSession, practice_id: str) -> list[AuditProject]:
    rows = await db.scalars(
        select(AuditProject)
        .where(AuditProject.practice_id == practice_id)
        .order_by(AuditProject.created_at.desc(), AuditProject.id)
    )
    return list(rows.all())


def billed_in_scope(project: AuditProject, codes: Iterable[Code]) -> bool:
    if project.billed_codes is None:
        return True
    wanted = set(project.billed_codes)
    return any(code.code in wanted for code in codes)


def may_be_in_scope(project: AuditProject, codes: tuple[Code, ...]) -> bool:
    return not codes or billed_in_scope(project, codes)


async def _practice_project(
    db: AsyncSession, actor: Actor, project_id: str, *, lock: bool | dict[str, bool]
) -> AuditProject:
    project = await db.get(AuditProject, project_id, with_for_update=lock, populate_existing=bool(lock))
    if project is None or project.practice_id != actor.practice_id:
        raise NotFound(NO_PROJECT)
    return project
