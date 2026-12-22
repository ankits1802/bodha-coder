from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends

from app.api.clearinghouse_bodies import CliaBody, FacilityBody
from app.api.responses.base import Created, ExactRoute
from app.api.responses.clearinghouse import FacilitiesView
from app.core.deps import Actor, Db, require
from app.core.roles import ADMINS
from app.services import facilities

router = APIRouter(tags=["practice"], route_class=ExactRoute)
Admin = Annotated[Actor, Depends(require(*ADMINS))]


@router.get("/practice/facilities", response_model=FacilitiesView)
async def listed(actor: Admin) -> dict[str, Any]:
    return facilities.facilities_view(actor.own_practice)


@router.post("/practice/facilities", response_model=Created)
async def add(body: FacilityBody, db: Db, actor: Admin) -> dict[str, str]:
    facility = await facilities.add_facility(db, actor, body.model_dump())
    return {"id": facility["id"]}


@router.put("/practice/facilities/{facility_id}", status_code=204)
async def change(facility_id: str, body: FacilityBody, db: Db, actor: Admin) -> None:
    await facilities.change_facility(db, actor, facility_id, body.model_dump())


@router.delete("/practice/facilities/{facility_id}", status_code=204)
async def remove(facility_id: str, db: Db, actor: Admin) -> None:
    await facilities.remove_facility(db, actor, facility_id)


@router.put("/practice/clia", status_code=204)
async def save_clia(body: CliaBody, db: Db, actor: Admin) -> None:
    await facilities.save_clia(db, actor, body.clia_number)
