from __future__ import annotations

from dataclasses import replace

from sqlalchemy import Column, exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Actor
from app.core.errors import NotFound
from app.models import AddendumRequest, Base, Practice, Provider, utcnow
from app.services.audit_log import record_access, record_activity
from app.services.intake_settings import intake_config
from app.services.level_followups import cancel_open_request
from app.services.provider_accounts import end_provider_sign_in
from app.services.provider_devices import revoke_devices

__all__ = [
    "DEACTIVATED",
    "PROVIDER_DEACTIVATED",
    "PROVIDER_REMOVED",
    "REMOVED",
    "end_provider_access",
    "forget_folders",
    "remove_provider",
]

REMOVED, DEACTIVATED = "removed", "deactivated"
PROVIDER_REMOVED = "provider removed"
PROVIDER_DEACTIVATED = "provider made inactive"
REQUEST_CANCELLED = "cancelled provider request"
PROVIDER_GONE = "the provider is no longer active"
OPEN_REQUEST = "sent"


async def remove_provider(db: AsyncSession, actor: Actor, provider_id: str) -> str:
    provider = await db.get(Provider, provider_id, with_for_update=True)
    if provider is None or provider.practice_id != actor.practice_id or provider.removed_at is not None:
        raise NotFound("provider not found")
    await end_provider_access(db, actor, provider)
    was_active, provider.active = provider.active, False
    if await _has_history(db, provider.id):
        if was_active:
            record_activity(db, actor, PROVIDER_DEACTIVATED, practice_id=provider.practice_id, detail=provider.name)
        await db.commit()
        return DEACTIVATED
    provider.removed_at = utcnow()
    record_activity(db, actor, PROVIDER_REMOVED, practice_id=provider.practice_id, detail=provider.name)
    await db.commit()
    return REMOVED


async def end_provider_access(db: AsyncSession, actor: Actor, provider: Provider) -> None:
    await end_provider_sign_in(db, actor, provider)
    await forget_folders(db, provider)
    await revoke_devices(db, provider)
    open_requests = select(AddendumRequest).where(
        AddendumRequest.provider_id == provider.id,
        AddendumRequest.practice_id == provider.practice_id,
        AddendumRequest.status == OPEN_REQUEST,
    )
    for request in (await db.scalars(open_requests.order_by(AddendumRequest.created_at))).all():
        await cancel_open_request(db, request)
        record_access(db, actor, REQUEST_CANCELLED, note_id=request.note_id, detail=PROVIDER_GONE)


def _provider_columns() -> list[Column]:
    return [
        key.parent
        for table in Base.metadata.sorted_tables
        for key in table.foreign_keys
        if key.column is Provider.__table__.c.id
    ]


async def _has_history(db: AsyncSession, provider_id: str) -> bool:
    for column in _provider_columns():
        if await db.scalar(select(exists().where(column == provider_id))):
            return True
    return False


async def forget_folders(db: AsyncSession, provider: Provider) -> None:
    practice = await db.get_one(Practice, provider.practice_id, with_for_update=True)
    config = intake_config(practice)
    kept = {name: chosen for name, chosen in config.provider_by_folder.items() if chosen != provider.id}
    if len(kept) != len(config.provider_by_folder):
        practice.intake = replace(config, provider_by_folder=kept).as_json()
