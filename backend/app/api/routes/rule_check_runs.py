from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import Field

from app.api.bodies import Body
from app.api.responses.base import ExactRoute
from app.api.responses.rule_check_runs import RuleCheckEstimate, RuleCheckProgress
from app.codes.project_rules import RULE_ID_LENGTH
from app.core.config import get_settings
from app.core.deps import Actor, Db, require
from app.core.model_prices import PriceBook
from app.core.roles import AUDITORS
from app.services import rule_check_requests
from app.services.rule_check_requests import ShownEstimate

router = APIRouter(tags=["audits"], route_class=ExactRoute)
Auditor = Annotated[Actor, Depends(require(*AUDITORS))]
RuleId = Annotated[str, Field(max_length=RULE_ID_LENGTH)]
MAX_SHOWN_RULES = 1000


@router.get("/audits/{project_id}/rules/checks", response_model=RuleCheckProgress)
async def progress(project_id: str, db: Db, actor: Auditor) -> dict[str, Any]:
    return await rule_check_requests.check_progress(db, actor, project_id)


class ShownEstimateBody(Body):
    notes: int = Field(ge=0)
    cents: int | None = Field(ge=0)
    rule_ids: list[RuleId] = Field(max_length=MAX_SHOWN_RULES)


@router.post("/audits/{project_id}/rules/checks/estimate", response_model=RuleCheckEstimate)
async def estimate(project_id: str, db: Db, actor: Auditor) -> dict[str, Any]:
    settings = get_settings()
    prices = PriceBook(settings.model_prices)
    return await rule_check_requests.check_estimate(db, actor, project_id, prices, settings.gemini_model)


@router.post("/audits/{project_id}/rules/checks", response_model=RuleCheckProgress)
async def start(project_id: str, body: ShownEstimateBody, db: Db, actor: Auditor) -> dict[str, Any]:
    settings = get_settings()
    prices = PriceBook(settings.model_prices)
    shown = ShownEstimate(body.notes, body.cents, tuple(body.rule_ids))
    return await rule_check_requests.start_checks(
        db, actor, project_id, shown, prices=prices, model=settings.gemini_model
    )
