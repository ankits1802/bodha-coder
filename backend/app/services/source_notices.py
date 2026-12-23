from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.roles import NOTE_KEEPERS
from app.models import InboxItem, SourceFile, User
from app.services.inbox import Notice, notify
from app.services.memberships import active_members

__all__ = ["FILES_TO_SPLIT", "tell_of_arrival"]

FILES_TO_SPLIT = "files_to_split"


async def tell_of_arrival(db: AsyncSession, source: SourceFile) -> None:
    if source.uploaded_by is not None:
        return
    told = select(InboxItem.user_id).where(
        InboxItem.practice_id == source.practice_id,
        InboxItem.kind == FILES_TO_SPLIT,
        InboxItem.read_at.is_(None),
    )
    people = active_members(source.practice_id, User.id, roles=NOTE_KEEPERS).where(User.id.not_in(told))
    await notify(db, source.practice_id, list(await db.scalars(people)), Notice(FILES_TO_SPLIT))
