from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.deps import ProviderActor
from app.core.security import digest, random_token
from app.models import Provider, ProviderDevice, utcnow
from app.models.provider_requests import DEVICE_ADDRESS_LENGTH, DEVICE_AGENT_LENGTH
from app.services.audit_log import record_provider_access

__all__ = [
    "DEVICE_FORGOTTEN",
    "DEVICE_REMEMBERED",
    "DEVICE_USED",
    "forget_device",
    "remember_device",
    "remembered",
    "revoke_devices",
]

DEVICE_REMEMBERED = "remembered this device"
DEVICE_USED = "verified by remembered device"
DEVICE_FORGOTTEN = "forgot this device"


async def remember_device(db: AsyncSession, actor: ProviderActor, provider: Provider) -> str:
    token = random_token()
    db.add(
        ProviderDevice(
            practice_id=actor.practice_id,
            provider_id=actor.provider_id,
            token_hash=digest(token),
            expires_at=utcnow() + timedelta(days=get_settings().provider_device_days),
            ip=(actor.ip or "")[:DEVICE_ADDRESS_LENGTH] or None,
            user_agent=(actor.user_agent or "")[:DEVICE_AGENT_LENGTH] or None,
        )
    )
    record_provider_access(db, actor, provider.name, DEVICE_REMEMBERED, note_id=None)
    return token


async def remembered(db: AsyncSession, token: str | None, provider: Provider) -> ProviderDevice | None:
    if not token:
        return None
    device = await db.scalar(select(ProviderDevice).where(ProviderDevice.token_hash == digest(token)))
    if (
        device is None
        or device.provider_id != provider.id
        or device.practice_id != provider.practice_id
        or device.revoked_at is not None
        or device.expires_at <= utcnow()
    ):
        return None
    device.last_used_at = utcnow()
    return device


async def forget_device(db: AsyncSession, actor: ProviderActor, token: str | None) -> None:
    provider = await db.get_one(Provider, actor.provider_id)
    if token:
        await db.execute(
            update(ProviderDevice)
            .where(
                ProviderDevice.token_hash == digest(token),
                ProviderDevice.provider_id == actor.provider_id,
                ProviderDevice.practice_id == actor.practice_id,
                ProviderDevice.revoked_at.is_(None),
            )
            .values(revoked_at=utcnow())
        )
    record_provider_access(db, actor, provider.name, DEVICE_FORGOTTEN, note_id=None)
    await db.commit()


async def revoke_devices(db: AsyncSession, provider: Provider) -> None:
    await db.execute(
        update(ProviderDevice)
        .where(ProviderDevice.provider_id == provider.id, ProviderDevice.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
