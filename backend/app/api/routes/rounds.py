from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends

from app.api.bodies import Body
from app.api.responses.base import ExactRoute
from app.api.responses.rounds import GroupRound, RoundApproved, SampledGroup, SampleResult
from app.api.wiring import Mail, Sealer
from app.core.deps import Actor, Db, require
from app.core.roles import APPROVERS, NOTE_READERS
from app.services import review_rounds, round_approval

router = APIRouter(prefix="/rounds", tags=["rounds"], route_class=ExactRoute)
Reader = Annotated[Actor, Depends(require(*NOTE_READERS))]
Approver = Annotated[Actor, Depends(require(*APPROVERS))]


class DrawBody(Body):
    level_group: SampledGroup


class CheckBody(Body):
    result: SampleResult


@router.get("/{level_group}", response_model=GroupRound)
async def group_round(level_group: SampledGroup, db: Db, actor: Reader) -> dict[str, Any]:
    return await review_rounds.round_view(db, actor, level_group)


@router.post("", response_model=GroupRound)
async def draw(body: DrawBody, db: Db, actor: Approver) -> dict[str, Any]:
    await review_rounds.draw_round(db, actor, body.level_group)
    return await review_rounds.round_view(db, actor, body.level_group)


@router.post("/{round_id}/samples/{note_id}", response_model=GroupRound)
async def check(round_id: str, note_id: str, body: CheckBody, db: Db, actor: Approver) -> dict[str, Any]:
    round_ = await review_rounds.check_sample(db, actor, round_id, note_id, result=body.result)
    return await review_rounds.round_view(db, actor, round_.level_group)


@router.post("/{round_id}/approve", response_model=RoundApproved)
async def approve(round_id: str, db: Db, mail: Mail, signer: Sealer, actor: Approver) -> dict[str, list[str]]:
    outcome = await round_approval.approve_round(db, mail, signer, actor, round_id)
    return {"approved": outcome.approved, "skipped": outcome.skipped, "more": outcome.more}
