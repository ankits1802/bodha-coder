from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select, update

from app.core.db import SessionFactory
from app.models import AddendumRequest, Note, ProviderMessage, ProviderMessageRequest, User
from tests.builders import maintenance

ADMIN = "admin@lakeside.example.com"
OPTIONS = ["Yes", "No", "Clinically undetermined", "Other"]
SIGNED_TEXT = "Addendum by Elena Varga, MD, 26 Nov 2026.\nWhat stage is the kidney disease? Stage 3b."


async def add_request(
    note_id: str,
    *,
    keys: tuple[str, ...],
    sent_at: datetime,
    status: str = "sent",
    answered_at: datetime | None = None,
    choices: tuple[str, ...] = (),
    notify_at: datetime | None = None,
) -> str:
    async with SessionFactory() as db:
        note = await db.get_one(Note, note_id)
        admin = await db.scalar(select(User.id).where(User.email == ADMIN))
        request = AddendumRequest(
            practice_id=note.practice_id,
            note_id=note.id,
            analysis_id=note.current_analysis_id,
            provider_id=note.provider_id,
            questions=[{"key": key, "text": f"Question {key}", "context": [], "options": OPTIONS} for key in keys],
            answers=[{"key": key, "choice": choice, "comment": None} for key, choice in zip(keys, choices, strict=True)]
            if choices
            else None,
            addendum_text=SIGNED_TEXT if status == "answered" else None,
            channel="email",
            expires_at=sent_at + timedelta(hours=72),
            hold_claim=False,
            status=status,
            sent_by=admin,
            created_at=sent_at,
            answered_at=answered_at,
            notify_at=notify_at,
        )
        db.add(request)
        await db.commit()
        return request.id


async def date_requests(note_id: str, *, asked_at: datetime, written_at: datetime | None = None) -> None:
    requests = select(AddendumRequest.id).where(AddendumRequest.note_id == note_id)
    messages = select(ProviderMessageRequest.message_id).where(ProviderMessageRequest.request_id.in_(requests))
    async with SessionFactory() as db:
        await maintenance(db)
        await db.execute(update(ProviderMessage).where(ProviderMessage.id.in_(messages)).values(created_at=asked_at))
        written = {"created_at": written_at, "notify_at": written_at} if written_at else {}
        if written:
            await db.execute(update(AddendumRequest).where(AddendumRequest.note_id == note_id).values(**written))
        await db.commit()
