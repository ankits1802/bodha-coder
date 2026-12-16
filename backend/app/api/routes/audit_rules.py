from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import Field

from app.api.bodies import Body
from app.api.responses.base import ExactRoute
from app.api.responses.project_rules import ProjectRules, RuleDraft
from app.api.wiring import TextModels
from app.codes.project_rules import MAX_COMBINED, MAX_EXAM_SYSTEMS, MAX_RULE_CODES, RULE_ID_LENGTH
from app.core.config import get_settings
from app.core.deps import Actor, Db, require
from app.core.model_prices import PriceBook
from app.core.roles import ADMINS, AUDITORS
from app.services import practice_audit_rules, project_rules, rule_drafts

router = APIRouter(tags=["audits"], route_class=ExactRoute)
Auditor = Annotated[Actor, Depends(require(*AUDITORS))]
Admin = Annotated[Actor, Depends(require(*ADMINS))]
ELEMENT_LENGTH = 40
SYSTEM_LENGTH = 40
CODE_LENGTH = 12


class RuleDraftBody(Body):
    text: str = Field(min_length=1, max_length=rule_drafts.MAX_REQUEST_CHARACTERS)


SystemName = Annotated[str, Field(max_length=SYSTEM_LENGTH)]
BilledCode = Annotated[str, Field(max_length=CODE_LENGTH)]
RuleId = Annotated[str, Field(max_length=RULE_ID_LENGTH)]


class RuleParamsBody(Body):
    count: int | None = None
    systems: list[SystemName] | None = Field(default=None, max_length=MAX_EXAM_SYSTEMS)
    codes: list[BilledCode] | None = Field(default=None, max_length=MAX_RULE_CODES)
    element: str | None = Field(default=None, max_length=ELEMENT_LENGTH)
    rule_ids: list[RuleId] | None = Field(default=None, max_length=MAX_COMBINED)


@router.get("/audits/{project_id}/rules", response_model=ProjectRules)
async def rules(project_id: str, db: Db, actor: Auditor) -> dict[str, Any]:
    return await project_rules.rules_of_project(db, actor, project_id)


@router.post("/audits/{project_id}/rules/draft", response_model=RuleDraft)
async def draft(project_id: str, body: RuleDraftBody, db: Db, actor: Auditor, model: TextModels) -> dict[str, Any]:
    prices = PriceBook(get_settings().model_prices)
    return await rule_drafts.draft_rules(db, actor, project_id, body.text, client=model, prices=prices)


@router.post("/audits/{project_id}/rules/{rule_id}/approve", response_model=ProjectRules)
async def approve(project_id: str, rule_id: str, db: Db, actor: Auditor) -> dict[str, Any]:
    return await project_rules.approve_rule(db, actor, project_id, rule_id)


@router.put("/audits/{project_id}/rules/{rule_id}", response_model=ProjectRules)
async def edit(project_id: str, rule_id: str, body: RuleParamsBody, db: Db, actor: Auditor) -> dict[str, Any]:
    return await project_rules.edit_rule(db, actor, project_id, rule_id, body.model_dump(exclude_none=True))


@router.delete("/audits/{project_id}/rules/{rule_id}", response_model=ProjectRules)
async def remove(project_id: str, rule_id: str, db: Db, actor: Auditor) -> dict[str, Any]:
    return await project_rules.remove_rule(db, actor, project_id, rule_id)


@router.post("/audits/{project_id}/rules/{rule_id}/include", response_model=ProjectRules)
async def include(project_id: str, rule_id: str, db: Db, actor: Auditor) -> dict[str, Any]:
    return await project_rules.include_rule(db, actor, project_id, rule_id)


@router.post("/audits/{project_id}/rules/{rule_id}/exclude", response_model=ProjectRules)
async def exclude(project_id: str, rule_id: str, db: Db, actor: Auditor) -> dict[str, Any]:
    return await project_rules.exclude_rule(db, actor, project_id, rule_id)


@router.get("/practice/rules", response_model=ProjectRules)
async def practice_rules(db: Db, actor: Auditor) -> dict[str, Any]:
    return await practice_audit_rules.rules_of_practice(db, actor)


@router.post("/practice/rules/draft", response_model=RuleDraft)
async def draft_practice_rules(body: RuleDraftBody, db: Db, actor: Admin, model: TextModels) -> dict[str, Any]:
    prices = PriceBook(get_settings().model_prices)
    return await rule_drafts.draft_practice_rules(db, actor, body.text, client=model, prices=prices)


@router.post("/practice/rules/{rule_id}/approve", response_model=ProjectRules)
async def approve_practice_rule(rule_id: str, db: Db, actor: Admin) -> dict[str, Any]:
    return await practice_audit_rules.approve_practice_rule(db, actor, rule_id)


@router.put("/practice/rules/{rule_id}", response_model=ProjectRules)
async def edit_practice_rule(rule_id: str, body: RuleParamsBody, db: Db, actor: Admin) -> dict[str, Any]:
    return await practice_audit_rules.edit_practice_rule(db, actor, rule_id, body.model_dump(exclude_none=True))


@router.delete("/practice/rules/{rule_id}", response_model=ProjectRules)
async def remove_practice_rule(rule_id: str, db: Db, actor: Admin) -> dict[str, Any]:
    return await practice_audit_rules.remove_practice_rule(db, actor, rule_id)
