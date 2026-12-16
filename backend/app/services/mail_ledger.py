from __future__ import annotations

import asyncio
import logging
from collections.abc import Coroutine
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Activity
from app.services.audit_log import record_activity

__all__ = ["RECIPIENT_FIELD", "mail_before_stopping", "mailed_to", "record_mailed"]

logger = logging.getLogger("bodha.mail_ledger")
RECIPIENT_FIELD = "recipient"


def record_mailed(db: AsyncSession, action: str, *, practice_id: str | None, detail: str, user_id: str) -> None:
    change = {"field": RECIPIENT_FIELD, "before": None, "after": user_id}
    record_activity(db, None, action, practice_id=practice_id, detail=detail, changes=[change])


async def mailed_to(db: AsyncSession, action: str, *, practice_id: str | None, detail: str) -> set[str]:
    practice = Activity.practice_id.is_(None) if practice_id is None else Activity.practice_id == practice_id
    rows = await db.scalars(
        select(Activity.changes).where(practice, Activity.action == action, Activity.detail == detail)
    )
    return {
        str(item["after"]) for changes in rows.all() for item in changes or [] if item.get("field") == RECIPIENT_FIELD
    }


async def mail_before_stopping(mailing: Coroutine[Any, Any, int], *, label: str) -> int:
    running = asyncio.ensure_future(mailing)
    try:
        return await asyncio.shield(running)
    except asyncio.CancelledError:
        await asyncio.wait([running])
        if not running.cancelled() and running.exception() is not None:
            logger.error("%s: the mail in flight when the worker stopped failed", label, exc_info=running.exception())
        raise
