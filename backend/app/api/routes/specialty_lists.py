from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import Field

from app.api.bodies import ID_LENGTH, Body
from app.api.responses.base import ExactRoute
from app.api.responses.specialty_lists import SpecialtyDraft, SpecialtyListView, SpecialtySummary
from app.api.routes.audit_rules import BilledCode, RuleDraftBody, RuleParamsBody
from app.api.wiring import TextModels
from app.codes.project_rules import RULE_KINDS
from app.core.config import get_settings
from app.core.deps import Actor, Db, require
from app.core.model_prices import PriceBook
from app.core.roles import ADMINS
from app.models.quality import PRESET_RULE_LENGTH, RULE_SOURCE_LENGTH
from app.services import specialty_drafts, specialty_lists

router = APIRouter(tags=["practice"], route_class=ExactRoute)
Admin = Annotated[Actor, Depends(require(*ADMINS))]
ProviderId = Annotated[str | None, Field(max_length=ID_LENGTH)]
KIND_LENGTH = max(len(kind) for kind in RULE_KINDS)


class ScopeBody(Body):
    provider_id: ProviderId = None
    revision: int = Field(ge=0)


class ListedRuleBody(Body):
    id: str | None = Field(default=None, max_length=PRESET_RULE_LENGTH)
    kind: str = Field(max_length=KIND_LENGTH)
    params: RuleParamsBody
    source: str | None = Field(default=None, max_length=RULE_SOURCE_LENGTH)


class SpecialtyListBody(ScopeBody):
    codes: list[BilledCode] = Field(max_length=specialty_lists.MAX_LISTED_CODES)
    rules: list[ListedRuleBody] = Field(max_length=specialty_lists.MAX_LISTED_RULES)


@router.get("/practice/specialty-lists", response_model=list[SpecialtySummary])
async def listed(db: Db, actor: Admin) -> list[dict[str, Any]]:
    return await specialty_lists.specialties_view(db, actor)


@router.post("/practice/specialty-lists/draft", response_model=SpecialtyDraft)
async def draft(body: RuleDraftBody, db: Db, actor: Admin, model: TextModels) -> dict[str, Any]:
    prices = PriceBook(get_settings().model_prices)
    return await specialty_drafts.draft_list_rules(db, actor, body.text, client=model, prices=prices)


@router.get("/practice/specialty-lists/{key}", response_model=SpecialtyListView)
async def shown(key: str, db: Db, actor: Admin, provider_id: str | None = None) -> dict[str, Any]:
    return await specialty_lists.list_view(db, actor, key, provider_id)


@router.put("/practice/specialty-lists/{key}", response_model=SpecialtyListView)
async def save(key: str, body: SpecialtyListBody, db: Db, actor: Admin) -> dict[str, Any]:
    values = body.model_dump(exclude={"provider_id", "rules"})
    rules = [{**rule.model_dump(), "params": rule.params.model_dump(exclude_none=True)} for rule in body.rules]
    values = {**values, "rules": rules}
    return await specialty_lists.save_list(db, actor, key, values, provider_id=body.provider_id)


@router.post("/practice/specialty-lists/{key}/restore", response_model=SpecialtyListView)
async def restore(key: str, body: ScopeBody, db: Db, actor: Admin) -> dict[str, Any]:
    return await specialty_lists.restore_list(db, actor, key, body.revision, provider_id=body.provider_id)
