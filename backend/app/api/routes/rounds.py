from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.bodies import Body
from app.api.responses.base import ExactRoute
from app.api.responses.rounds import GroupRound, RoundApproved, SampledGroup, SampleResult
from app.api.wiring import Mail, Sealer
from app.core.deps import Actor, Db, require
from app.core.plurals import counted
from app.core.roles import APPROVERS, NOTE_READERS
from app.services import audit_projects, review_rounds, round_approval
from app.services.audit_log import record_access

router = APIRouter(prefix="/rounds", tags=["rounds"], route_class=ExactRoute)
Reader = Annotated[Actor, Depends(require(*NOTE_READERS))]
Approver = Annotated[Actor, Depends(require(*APPROVERS))]
ProjectId = Annotated[str | None, Query(max_length=36)]


class DrawBody(Body):
    level_group: SampledGroup
    project_id: str | None = Field(default=None, max_length=36)


class CheckBody(Body):
    result: SampleResult


async def _scope(db: AsyncSession, actor: Actor, project_id: str | None) -> str | None:
    if project_id is None:
        return None
    return (await audit_projects.project_to_review(db, actor, project_id)).id


@router.get("/{level_group}", response_model=GroupRound)
async def group_round(level_group: SampledGroup, db: Db, actor: Reader, project_id: ProjectId = None) -> dict[str, Any]:
    scope = await _scope(db, actor, project_id)
    view = await review_rounds.round_view(db, actor, level_group, project_id=scope)
    samples = view["round"]["samples"] if view["round"] else []
    if samples:
        where = f" in project {scope}" if scope else ""
        detail = f"{level_group.replace('_', ' ')} round{where}, {counted(len(samples), 'row')}"
        record_access(db, actor, "listed notes", detail=detail, seen=[sample["note_id"] for sample in samples])
        await db.commit()
    return view


@router.post("", response_model=GroupRound)
async def draw(body: DrawBody, db: Db, actor: Approver) -> dict[str, Any]:
    scope = await _scope(db, actor, body.project_id)
    await review_rounds.draw_round(db, actor, body.level_group, project_id=scope)
    return await review_rounds.round_view(db, actor, body.level_group, project_id=scope)


@router.post("/{round_id}/samples/{note_id}", response_model=GroupRound)
async def check(round_id: str, note_id: str, body: CheckBody, db: Db, actor: Approver) -> dict[str, Any]:
    round_ = await review_rounds.check_sample(db, actor, round_id, note_id, result=body.result)
    return await review_rounds.round_view(db, actor, round_.level_group, project_id=round_.project_id)


@router.post("/{round_id}/approve", response_model=RoundApproved)
async def approve(round_id: str, db: Db, mail: Mail, signer: Sealer, actor: Approver) -> dict[str, list[str]]:
    outcome = await round_approval.approve_round(db, mail, signer, actor, round_id)
    return {"approved": outcome.approved, "skipped": outcome.skipped, "more": outcome.more}
