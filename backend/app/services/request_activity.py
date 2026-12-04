from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ProviderMessage, ProviderMessageRequest

__all__ = [
    "ASKED",
    "MAILED_ROLES",
    "REMIND_GAP",
    "REMINDER",
    "WITHDRAWN",
    "MessageFacts",
    "message_facts",
    "remind_after",
]

ASKED = "asked"
REMINDER = "reminder"
WITHDRAWN = "withdrawn"
MAILED_ROLES = (ASKED, REMINDER)
REMIND_GAP = timedelta(hours=24)


@dataclass(frozen=True)
class MessageFacts:
    first_sent: datetime | None = None
    last_sent: datetime | None = None
    reminders: int = 0
    last_reminded: datetime | None = None
    withdrawn_told: bool = False


async def message_facts(db: AsyncSession, request_ids: Sequence[str]) -> dict[str, MessageFacts]:
    if not request_ids:
        return {}
    rows = await db.execute(
        select(ProviderMessageRequest.request_id, ProviderMessageRequest.role, ProviderMessage.created_at)
        .join(ProviderMessage, ProviderMessage.id == ProviderMessageRequest.message_id)
        .where(ProviderMessageRequest.request_id.in_(list(request_ids)))
        .order_by(ProviderMessage.created_at)
    )
    facts: dict[str, MessageFacts] = {}
    for request_id, role, sent_at in rows.all():
        facts[request_id] = _with(facts.get(request_id, MessageFacts()), role, sent_at)
    return facts


def remind_after(facts: MessageFacts | None) -> datetime | None:
    if facts is None or facts.last_sent is None:
        return None
    return facts.last_sent + REMIND_GAP


def _with(facts: MessageFacts, role: str, sent_at: datetime) -> MessageFacts:
    if role == WITHDRAWN:
        return MessageFacts(facts.first_sent, facts.last_sent, facts.reminders, facts.last_reminded, True)
    reminded = role == REMINDER
    return MessageFacts(
        facts.first_sent or sent_at,
        sent_at,
        facts.reminders + reminded,
        sent_at if reminded else facts.last_reminded,
        facts.withdrawn_told,
    )
