from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select

from app.core.db import SessionFactory
from app.models import AddendumRequest, Note, User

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
