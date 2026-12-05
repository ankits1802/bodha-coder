from __future__ import annotations

from dataclasses import replace

from sqlalchemy import Column, exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Actor
from app.core.errors import NotFound
from app.models import Base, Practice, Provider
from app.services.audit_log import record_activity
from app.services.intake_settings import intake_config

__all__ = ["DEACTIVATED", "DELETED", "PROVIDER_DEACTIVATED", "PROVIDER_DELETED", "remove_provider"]

DELETED, DEACTIVATED = "deleted", "deactivated"
PROVIDER_DELETED = "provider deleted"
PROVIDER_DEACTIVATED = "provider made inactive"


async def remove_provider(db: AsyncSession, actor: Actor, provider_id: str) -> str:
    provider = await db.get(Provider, provider_id, with_for_update=True)
    if provider is None or provider.practice_id != actor.practice_id:
        raise NotFound("provider not found")
    if await _has_history(db, provider.id):
        provider.active = False
        record_activity(db, actor, PROVIDER_DEACTIVATED, practice_id=provider.practice_id, detail=provider.name)
        await db.commit()
        return DEACTIVATED
    await _forget_folders(db, provider)
    await db.delete(provider)
    record_activity(db, actor, PROVIDER_DELETED, practice_id=provider.practice_id, detail=provider.name)
    await db.commit()
    return DELETED


def _provider_columns() -> list[Column]:
    return [
        key.parent
        for table in Base.metadata.sorted_tables
        for key in table.foreign_keys
        if key.column.table.name == Provider.__tablename__
    ]


async def _has_history(db: AsyncSession, provider_id: str) -> bool:
    for column in _provider_columns():
        if await db.scalar(select(exists().where(column == provider_id))):
            return True
    return False


async def _forget_folders(db: AsyncSession, provider: Provider) -> None:
    practice = await db.get_one(Practice, provider.practice_id, with_for_update=True)
    config = intake_config(practice)
    kept = {name: chosen for name, chosen in config.provider_by_folder.items() if chosen != provider.id}
    if len(kept) != len(config.provider_by_folder):
        practice.intake = replace(config, provider_by_folder=kept).as_json()
