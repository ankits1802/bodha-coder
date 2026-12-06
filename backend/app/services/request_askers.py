from __future__ import annotations

from collections.abc import Mapping

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AddendumRequest
from app.services.inbox import BODHA

__all__ = ["BODHA_SENDER", "asker_in", "asker_of", "sender_label"]

BODHA_SENDER = BODHA
AFTER_REQUEST = "{bodha}, after the request from {name}"


async def asker_of(db: AsyncSession, request: AddendumRequest) -> str | None:
    if request.sent_by is not None or request.follows_request_id is None:
        return request.sent_by
    return await db.scalar(select(AddendumRequest.sent_by).where(AddendumRequest.id == request.follows_request_id))


def asker_in(request: AddendumRequest, senders: Mapping[str, str | None]) -> str | None:
    if request.sent_by is not None or request.follows_request_id is None:
        return request.sent_by
    return senders.get(request.follows_request_id)


def sender_label(request: AddendumRequest, names: Mapping[str, str], asker: str | None) -> str:
    if request.sent_by is not None:
        return names.get(request.sent_by, "")
    name = names.get(asker or "")
    return AFTER_REQUEST.format(bodha=BODHA_SENDER, name=name) if name else BODHA_SENDER
