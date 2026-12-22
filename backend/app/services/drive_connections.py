from __future__ import annotations

import asyncio
import logging
from collections.abc import Iterable
from typing import Any

from sqlalchemy import Select, Update, exists, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.google_drive_auth import (
    DriveAccount,
    DriveAuthorizer,
    DriveAuthUnavailable,
    DriveGrant,
    DriveGrantRevoked,
)
from app.core.config import GooglePicker, get_settings
from app.core.db import hold_transaction_lock
from app.core.deps import Actor
from app.core.errors import DriveAccountInUse, DriveConsentAgain, DriveNotConnected, Invalid, Unavailable
from app.core.secret_box import SecretBox
from app.models import ACCESS_DETAIL_LENGTH, utcnow
from app.models.drive import DISCONNECTED, DRIVE_SCOPE_LENGTH, REFUSED, REPLACED, DriveConnection
from app.services.audit_log import SystemActor, record_access, record_system_access

__all__ = [
    "DRIVE_CONNECTED",
    "DRIVE_DISCONNECTED",
    "DRIVE_FILE_SCOPE",
    "DRIVE_REFUSED",
    "DriveKeyUnavailable",
    "connect_drive",
    "disconnect_drive",
    "drive_box",
    "drive_status",
    "end_drive_connections",
    "lasting_picker",
    "mint_access",
    "revoke_grants",
]

logger = logging.getLogger("bodha.drive")
DRIVE_FILE_SCOPE = "https://www.googleapis.com/auth/drive.file"
DRIVE_CONNECTED = "connected Google Drive"
DRIVE_DISCONNECTED = "disconnected Google Drive"
DRIVE_REFUSED = "Google ended the Google Drive connection"
DRIVE_ENDER = SystemActor("bodha-drive", "Bodha")
TOKEN_PREFIX = "v1:"
LOCK_PREFIX = "drive-connection:"
NOT_SET_UP = "Google Drive connections are not set up on this server yet"
UNREADABLE = "this Google Drive connection cannot be read on this server; disconnect and connect it again"
NOT_CONNECTED = "Google Drive is not connected; connect it again"
CONSENT_AGAIN = "Google gave no lasting access; connect Google Drive again"
ACCOUNT_IN_USE = "that Google account's Drive is already connected by another person; connect another Google account"
SCOPE_REFUSED = "Google Drive access was not granted"


class DriveKeyUnavailable(Unavailable):
    pass


def drive_box() -> SecretBox:
    keys = get_settings().drive_token_encryption_key
    return SecretBox(TOKEN_PREFIX, keys, DriveKeyUnavailable, NOT_SET_UP, UNREADABLE)


def lasting_picker() -> GooglePicker | None:
    settings = get_settings()
    picker = settings.google_picker
    secret = settings.google_client_secret.get_secret_value().strip() if settings.google_client_secret else ""
    if picker is None or not secret or not drive_box().ready:
        return None
    return picker


async def drive_status(db: AsyncSession, actor: Actor) -> dict[str, Any]:
    return _view(await _live(db, actor))


async def connect_drive(db: AsyncSession, actor: Actor, authorizer: DriveAuthorizer, code: str) -> dict[str, Any]:
    box = _ready(authorizer)
    grant = await authorizer.exchange(code)
    if DRIVE_FILE_SCOPE not in grant.scopes:
        raise Invalid(SCOPE_REFUSED)
    account = await authorizer.account(grant.access_token)
    await hold_transaction_lock(db, LOCK_PREFIX + actor.user.id)
    sealed = await _sealed_token(db, actor, box, grant, account)
    if sealed is None:
        in_use = await _subject_live(db, account.subject)
        await db.rollback()
        if in_use:
            raise DriveAccountInUse(ACCOUNT_IN_USE)
        await authorizer.revoke(grant.access_token)
        raise DriveConsentAgain(CONSENT_AGAIN)
    unused = await _replaced(db, box, await _live(db, actor), account)
    connection = DriveConnection(
        practice_id=actor.practice_id,
        user_id=actor.user.id,
        sealed_refresh_token=sealed,
        scope=" ".join(sorted(grant.scopes))[:DRIVE_SCOPE_LENGTH],
        google_email=account.email,
        google_subject=account.subject,
        last_used_at=utcnow(),
    )
    db.add(connection)
    record_access(db, actor, DRIVE_CONNECTED, detail=account.email[:ACCESS_DETAIL_LENGTH])
    await db.commit()
    if unused is not None:
        await revoke_grants(authorizer, [unused])
    return _view(connection)


async def mint_access(db: AsyncSession, actor: Actor, authorizer: DriveAuthorizer) -> dict[str, Any]:
    box = _ready(authorizer)
    connection = await _live(db, actor)
    sealed = connection.sealed_refresh_token if connection else None
    if connection is None or sealed is None:
        raise DriveNotConnected(NOT_CONNECTED)
    refresh_token = box.open(sealed)
    await db.commit()
    try:
        access = await authorizer.refresh(refresh_token)
    except DriveGrantRevoked as error:
        await _refused(db, actor, connection)
        raise DriveNotConnected(NOT_CONNECTED) from error
    used: dict[str, Any] = {"last_used_at": utcnow()}
    if not box.is_current(sealed):
        used["sealed_refresh_token"] = box.seal(refresh_token)
    await db.execute(_still_live(connection).values(**used))
    await db.commit()
    return {"access_token": access.access_token, "expires_in": access.expires_in}


async def disconnect_drive(db: AsyncSession, actor: Actor, authorizer: DriveAuthorizer) -> dict[str, Any]:
    box = _ready(authorizer)
    await hold_transaction_lock(db, LOCK_PREFIX + actor.user.id)
    connection = await _live(db, actor)
    if connection is None or connection.sealed_refresh_token is None:
        return _view(None)
    token = _opened(box, connection.sealed_refresh_token)
    if token is not None and not await _subject_live(db, connection.google_subject, besides=connection.id):
        await authorizer.revoke(token)
    _end(connection, DISCONNECTED)
    record_access(db, actor, DRIVE_DISCONNECTED, detail=connection.google_email[:ACCESS_DETAIL_LENGTH])
    await db.commit()
    return _view(None)


async def end_drive_connections(db: AsyncSession, practice_id: str, *, user_id: str | None = None) -> list[str]:
    query = _live_query().where(DriveConnection.practice_id == practice_id)
    if user_id is not None:
        await hold_transaction_lock(db, LOCK_PREFIX + user_id)
        query = query.where(DriveConnection.user_id == user_id)
    held: dict[str, str | None] = {}
    for connection in (await db.scalars(query.order_by(DriveConnection.id).with_for_update())).all():
        if connection.sealed_refresh_token is not None:
            held[connection.google_subject] = _opened(drive_box(), connection.sealed_refresh_token)
        _end(connection, DISCONNECTED)
        detail = connection.google_email[:ACCESS_DETAIL_LENGTH]
        record_system_access(db, DRIVE_ENDER, practice_id, DRIVE_DISCONNECTED, detail=detail)
    await db.flush()
    return [token for subject, token in held.items() if token is not None and not await _subject_live(db, subject)]


async def revoke_grants(authorizer: DriveAuthorizer, tokens: Iterable[str]) -> None:
    await asyncio.gather(*(_revoke_quietly(authorizer, token) for token in tokens))


async def _replaced(
    db: AsyncSession, box: SecretBox, current: DriveConnection | None, account: DriveAccount
) -> str | None:
    if current is None or current.sealed_refresh_token is None:
        return None
    token = _opened(box, current.sealed_refresh_token)
    kept = current.google_subject == account.subject
    kept = kept or await _subject_live(db, current.google_subject, besides=current.id)
    _end(current, REPLACED)
    await db.flush()
    return None if kept else token


async def _revoke_quietly(authorizer: DriveAuthorizer, token: str) -> None:
    try:
        await authorizer.revoke(token)
    except DriveAuthUnavailable as error:
        logger.warning("a Google Drive grant no longer used was not ended at Google (%s)", type(error).__name__)


def _ready(authorizer: DriveAuthorizer) -> SecretBox:
    box = drive_box()
    if not authorizer.enabled or not box.ready:
        raise Unavailable(NOT_SET_UP)
    return box


def _opened(box: SecretBox, sealed: str) -> str | None:
    try:
        return box.open(sealed)
    except DriveKeyUnavailable:
        return None


def _view(connection: DriveConnection | None) -> dict[str, Any]:
    if connection is None:
        return {"connected": False, "email": None}
    return {"connected": True, "email": connection.google_email}


def _live_query() -> Select[tuple[DriveConnection]]:
    return select(DriveConnection).where(DriveConnection.revoked_at.is_(None))


async def _live(db: AsyncSession, actor: Actor) -> DriveConnection | None:
    query = _live_query().where(
        DriveConnection.practice_id == actor.practice_id, DriveConnection.user_id == actor.user.id
    )
    return await db.scalar(query)


async def _sealed_token(
    db: AsyncSession, actor: Actor, box: SecretBox, grant: DriveGrant, account: DriveAccount
) -> str | None:
    if grant.refresh_token is not None:
        return box.seal(grant.refresh_token)
    query = (
        _live_query()
        .where(DriveConnection.user_id == actor.user.id, DriveConnection.google_subject == account.subject)
        .order_by(DriveConnection.created_at.desc())
        .limit(1)
    )
    kept = await db.scalar(query)
    if kept is None or kept.sealed_refresh_token is None:
        return None
    return box.seal(box.open(kept.sealed_refresh_token))


async def _subject_live(db: AsyncSession, subject: str, *, besides: str | None = None) -> bool:
    others = _live_query().where(DriveConnection.google_subject == subject)
    if besides is not None:
        others = others.where(DriveConnection.id != besides)
    return bool(await db.scalar(select(exists(others))))


def _end(connection: DriveConnection, reason: str) -> None:
    connection.revoked_at = utcnow()
    connection.revoked_reason = reason
    connection.sealed_refresh_token = None


def _still_live(connection: DriveConnection) -> Update:
    return update(DriveConnection).where(DriveConnection.id == connection.id, DriveConnection.revoked_at.is_(None))


async def _refused(db: AsyncSession, actor: Actor, connection: DriveConnection) -> None:
    ended = _still_live(connection).values(revoked_at=utcnow(), revoked_reason=REFUSED, sealed_refresh_token=None)
    await db.execute(ended)
    record_access(db, actor, DRIVE_REFUSED, detail=connection.google_email[:ACCESS_DETAIL_LENGTH])
    await db.commit()
