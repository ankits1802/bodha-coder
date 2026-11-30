from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Actor
from app.core.errors import Conflict, NotFound
from app.models import CLOSED_STATUSES, Practice
from app.services.audit_log import record_activity
from app.services.practice_setup import checked_checks, practice_checks

__all__ = ["CHECKS_SET_BY_HQ", "CLOSED_REFUSED", "set_practice_checks"]

CHECKS_SET_BY_HQ = "practice checks changed"
CLOSED_REFUSED = "a closed practice cannot be changed"
ON, OFF = "on", "off"


async def set_practice_checks(db: AsyncSession, actor: Actor, practice_id: str, checks: dict[str, bool]) -> None:
    practice = await db.get(Practice, practice_id, with_for_update=True)
    if practice is None:
        raise NotFound("practice not found")
    if practice.status in CLOSED_STATUSES:
        raise Conflict(CLOSED_REFUSED)
    before = practice_checks(practice)
    practice.checks = checked_checks(practice, checks)
    changes = [
        {"field": f"checks.{key}", "before": ON if before[key] else OFF, "after": ON if on else OFF}
        for key, on in practice.checks.items()
        if before.get(key, False) != on
    ]
    detail = ", ".join(key for key, on in practice.checks.items() if on) or "none"
    record_activity(db, actor, CHECKS_SET_BY_HQ, practice_id=practice.id, detail=detail, changes=changes)
    await db.commit()
