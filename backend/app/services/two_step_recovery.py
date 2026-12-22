from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Client
from app.core.errors import Conflict, Invalid, NotFound
from app.models import REALMS, User
from app.services.account_lookup import account_by_email
from app.services.audit_log import record_activity
from app.services.auth_events import AuthEventFacts, record_auth_event
from app.services.recovery_codes import clear_recovery_codes
from app.services.sso_recovery import REASON_MIN, SUPPORT_AUTHOR
from app.services.two_step import forget_two_step
from app.services.user_sessions import end_all_sessions

__all__ = ["CLEARED", "clear_two_step"]

CLEARED = "two-step reset"


async def clear_two_step(db: AsyncSession, email: str, realm: str, *, reason: str) -> User:
    why = reason.strip()
    if len(why) < REASON_MIN:
        raise Invalid("give the reason and how the person was identified")
    if realm not in REALMS:
        raise Invalid(f"choose one of {', '.join(REALMS)}")
    person = await account_by_email(db, email, (realm,))
    if person is None:
        raise NotFound("no account uses that email there")
    if not person.mfa_enabled:
        raise Conflict("two-step verification is not on for this account")
    forget_two_step(person)
    await clear_recovery_codes(db, person)
    client, detail = Client(None, None), f"by {SUPPORT_AUTHOR}: {why}"
    await record_auth_event(db, "two_step_off", person, AuthEventFacts(client, detail=detail))
    await end_all_sessions(db, person, reason=CLEARED, client=client)
    record_activity(db, None, CLEARED, practice_id=None, detail=f"{person.name}, {detail}")
    await db.commit()
    return person
