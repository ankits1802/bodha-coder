from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import Field, StringConstraints

from app.api.bodies import Body
from app.api.responses.base import ExactRoute
from app.api.responses.repeat_visits import RepeatVisits
from app.core.deps import Actor, Db, require
from app.core.roles import ADMINS, STAFF_ROLES
from app.services import copied_text_window, repeat_visit_refresh, repeat_visit_settings
from app.services.repeat_visit_settings import (
    MAX_DAYS,
    MAX_SPECIALTIES,
    MAX_VISITS,
    MAX_WINDOWS,
    MIN_DAYS,
    MIN_VISITS,
    SPECIALTY_LENGTH,
    RepeatWindow,
)

router = APIRouter(tags=["practice"], route_class=ExactRoute)
Admin = Annotated[Actor, Depends(require(*ADMINS))]
Member = Annotated[Actor, Depends(require(*STAFF_ROLES))]
SpecialtyText = Annotated[str, StringConstraints(min_length=1, max_length=SPECIALTY_LENGTH)]


class RepeatWindowBody(Body):
    visits: int = Field(ge=MIN_VISITS, le=MAX_VISITS)
    days: int = Field(ge=MIN_DAYS, le=MAX_DAYS)


class RepeatVisitsBody(Body):
    windows: list[RepeatWindowBody] = Field(max_length=MAX_WINDOWS)
    skip_specialties: list[SpecialtyText] = Field(max_length=MAX_SPECIALTIES)
    include_facility_rounds: bool


@router.get("/practice/repeat-visits", response_model=RepeatVisits)
async def repeat_visits(actor: Member) -> dict[str, Any]:
    return copied_text_window.repeat_visits_view(repeat_visit_settings.repeat_settings(actor.own_practice))


@router.put("/practice/repeat-visits", response_model=RepeatVisits)
async def save_repeat_visits(body: RepeatVisitsBody, db: Db, actor: Admin) -> dict[str, Any]:
    windows = [RepeatWindow(days=window.days, visits=window.visits) for window in body.windows]
    return await repeat_visit_refresh.save_repeat_settings(
        db,
        actor,
        windows=windows,
        skip_specialties=body.skip_specialties,
        include_facility_rounds=body.include_facility_rounds,
    )
