from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends

from app.api.drive_bodies import DriveConnectBody
from app.api.responses.base import ExactRoute
from app.api.responses.drive import DriveAccessView, DriveConnectionView
from app.api.wiring import DriveAuth
from app.core.deps import Actor, Db, require
from app.core.roles import UPLOADERS
from app.services.drive_connections import connect_drive, disconnect_drive, drive_status, mint_access

router = APIRouter(tags=["google drive"], route_class=ExactRoute)
Uploader = Annotated[Actor, Depends(require(*UPLOADERS))]
CONNECTION = "/drive/connection"


@router.get(CONNECTION, response_model=DriveConnectionView)
async def status(db: Db, actor: Uploader) -> dict[str, Any]:
    return await drive_status(db, actor)


@router.post(CONNECTION, response_model=DriveConnectionView)
async def connect(body: DriveConnectBody, db: Db, actor: Uploader, authorizer: DriveAuth) -> dict[str, Any]:
    return await connect_drive(db, actor, authorizer, body.code)


@router.get(f"{CONNECTION}/access-token", response_model=DriveAccessView)
async def access_token(db: Db, actor: Uploader, authorizer: DriveAuth) -> dict[str, Any]:
    return await mint_access(db, actor, authorizer)


@router.delete(CONNECTION, response_model=DriveConnectionView)
async def disconnect(db: Db, actor: Uploader, authorizer: DriveAuth) -> dict[str, Any]:
    return await disconnect_drive(db, actor, authorizer)
