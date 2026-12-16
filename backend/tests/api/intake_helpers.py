from __future__ import annotations

import hashlib
from datetime import UTC, datetime

from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import SessionFactory
from app.core.model_prices import PriceBook
from app.models import Note
from app.services.file_reads import FieldReader
from app.services.intake import poll_intake
from tests.builders import Practice
from tests.fakes import FakeListingStore, text_pdf
from tests.file_fakes import FakeFileModel

NOW = datetime(2026, 11, 27, 15, 0, tzinfo=UTC)
NOTE_NAME = "2026-11-20 - REYES MARISOL - 99214 - Progress.pdf"
DROPPED_PDF = text_pdf("Follow-up visit for diabetes.")


def checksum(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


async def turn_on(harness, practice, **changes):
    values = {
        "enabled": True,
        "prefix": "inbox",
        "provider_by_folder": {"varga": practice.provider_id},
        "place_code": "11",
        "visit_type": "Established patient",
        **changes,
    }
    return await harness.client.put("/api/practice/intake", headers=practice.admin, json=values)


async def poll(store: FakeListingStore, model: FakeFileModel | None = None) -> int:
    fields = FieldReader(model, PriceBook(get_settings().model_prices)) if model is not None else None
    async with SessionFactory() as db:
        return await poll_intake(db, store, NOW, fields=fields)


async def payers_by_checksum(practice: Practice) -> dict[str, str | None]:
    async with SessionFactory() as db:
        notes = (await db.scalars(select(Note).where(Note.practice_id == practice.id))).all()
    return {note.file_sha256: note.payer for note in notes}
