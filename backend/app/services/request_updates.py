from __future__ import annotations

import logging
from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.messenger import Messenger
from app.core.config import get_settings
from app.core.deps import Actor
from app.core.errors import Unavailable
from app.models import AddendumRequest, Practice, Provider, User
from app.services.audit_log import record_activity
from app.services.memberships import active_members
from app.services.request_askers import asker_of

__all__ = ["ANSWERED_UPDATE", "EXPIRED_UPDATE", "set_request_update_preference", "tell_senders", "update_email"]

logger = logging.getLogger("bodha.request_updates")
ANSWERED_UPDATE = "answered"
EXPIRED_UPDATE = "expired"
PREFERENCE_CHANGED = "request update preference"


def update_email(kind: str, *, practice: str, provider: str, count: int, link: str) -> tuple[str, str]:
    requests = "1 request" if count == 1 else f"{count} requests"
    if kind == ANSWERED_UPDATE:
        subject = f"{provider} answered - {practice}"
        lead = f"{provider} answered {requests} you sent at {practice}."
    else:
        subject = f"A request to {provider} expired - {practice}"
        lead = f"{requests.capitalize()} you sent to {provider} at {practice} expired without an answer."
    return subject, f"{lead}\nOpen in Bodha Assure: {link}"


async def tell_senders(db: AsyncSession, messenger: Messenger, requests: Sequence[AddendumRequest], kind: str) -> int:
    grouped: dict[tuple[str, str, str], list[AddendumRequest]] = {}
    for request in requests:
        asker = await asker_of(db, request)
        if asker is not None:
            grouped.setdefault((request.practice_id, asker, request.provider_id), []).append(request)
    told = 0
    for key, sent in grouped.items():
        told += await _tell(db, messenger, key, sent, kind)
    return told


async def set_request_update_preference(db: AsyncSession, actor: Actor, *, enabled: bool) -> bool:
    actor.user.notify_request_updates = enabled
    detail = "on" if enabled else "off"
    record_activity(db, actor, PREFERENCE_CHANGED, practice_id=actor.practice_id, detail=detail)
    await db.commit()
    return actor.user.notify_request_updates


async def _tell(
    db: AsyncSession, messenger: Messenger, key: tuple[str, str, str], sent: list[AddendumRequest], kind: str
) -> int:
    practice_id, user_id, provider_id = key
    email = await db.scalar(
        active_members(practice_id, User.email).where(User.id == user_id, User.notify_request_updates.is_(True))
    )
    if email is None:
        return 0
    practice = await db.get_one(Practice, practice_id)
    provider = await db.get_one(Provider, provider_id)
    notes = {item.note_id for item in sent}
    link = (
        f"{get_settings().app_url}/notes/{next(iter(notes))}" if len(notes) == 1 else f"{get_settings().app_url}/inbox"
    )
    subject, body = update_email(kind, practice=practice.name, provider=provider.name, count=len(sent), link=link)
    try:
        await messenger.email(email, subject=subject, body=body)
    except Unavailable as error:
        logger.warning("request update for user %s not sent: %s", user_id, error.message)
        return 0
    return 1
