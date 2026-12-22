from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ProviderMessage

__all__ = ["link_retired"]


async def link_retired(db: AsyncSession, message_id: str) -> bool:
    return await db.scalar(select(ProviderMessage.retired_at).where(ProviderMessage.id == message_id)) is not None
