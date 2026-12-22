from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import digest, next_refresh_token
from app.models import Practice, Session

__all__ = ["PREVIOUS_TOKEN_WINDOW", "known_session", "past_practice_limit", "rotate", "usable_session"]

PREVIOUS_TOKEN_WINDOW = timedelta(seconds=60)


async def known_session(db: AsyncSession, refresh: str) -> Session | None:
    presented = digest(refresh)
    return await db.scalar(
        select(Session)
        .where(or_(Session.refresh_hash == presented, Session.previous_hash == presented))
        .with_for_update()
        .execution_options(populate_existing=True)
    )


async def usable_session(db: AsyncSession, refresh: str, now: datetime) -> Session | None:
    session = await known_session(db, refresh)
    if session is None or session.revoked_at is not None or session.expires_at < now:
        return None
    if session.refresh_hash == digest(refresh) or _just_replaced(session, refresh, now):
        return session
    return None


def past_practice_limit(practice: Practice | None, last_used_at: datetime, now: datetime) -> bool:
    if practice is None:
        return False
    allowed = practice.idle_minutes + get_settings().access_token_minutes
    return now - last_used_at > timedelta(minutes=allowed)


def rotate(session: Session, refresh: str, now: datetime) -> str:
    following = next_refresh_token(refresh)
    if session.refresh_hash == digest(refresh):
        session.previous_hash, session.refresh_hash, session.rotated_at = digest(refresh), digest(following), now
    session.last_used_at = now
    return following


def _just_replaced(session: Session, refresh: str, now: datetime) -> bool:
    if session.rotated_at is None or now - session.rotated_at > PREVIOUS_TOKEN_WINDOW:
        return False
    return session.refresh_hash == digest(next_refresh_token(refresh))
