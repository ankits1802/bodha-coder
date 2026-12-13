from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.object_store import ObjectStore
from app.adapters.ocr import OcrWord, PageLines
from app.models import Note, OcrRun
from app.models.ocr_runs import OCR_OUTCOMES

__all__ = [
    "SCAN_TEXT_ACTION",
    "SKIPPED_WORDS_VERSION",
    "WAITING",
    "WORDS_STATES",
    "WORDS_TYPE",
    "WORDS_VERSION",
    "WordsFile",
    "current_run",
    "document_words",
    "shows_words",
    "stored_words",
    "words_file",
]

WORDS_VERSION = 1
SKIPPED_WORDS_VERSION = 2
WORDS_TYPE = "application/json"
WAITING = "waiting"
WORDS_STATES = (*OCR_OUTCOMES, WAITING)
SCAN_TEXT_ACTION = "opened scanned page text"


class WordsPage(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    page: int = Field(ge=1)
    lines: list[list[OcrWord]]


class WordsFile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: Literal[1, 2]
    pages: list[WordsPage]
    skipped: list[int] = Field(default_factory=list)


def words_file(pages: Mapping[int, PageLines], skipped: Sequence[int]) -> bytes:
    read = [WordsPage(page=number, lines=[list(line) for line in pages[number]]) for number in sorted(pages)]
    if not skipped:
        return WordsFile(version=WORDS_VERSION, pages=read).model_dump_json(exclude={"skipped"}).encode()
    return WordsFile(version=SKIPPED_WORDS_VERSION, pages=read, skipped=sorted(skipped)).model_dump_json().encode()


def stored_words(data: bytes) -> WordsFile:
    return WordsFile.model_validate_json(data)


async def current_run(db: AsyncSession, note: Note) -> OcrRun | None:
    return await db.scalar(select(OcrRun).where(OcrRun.note_id == note.id, OcrRun.file_sha256 == note.file_sha256))


def shows_words(words: dict[str, Any]) -> bool:
    return any(page["lines"] for page in words["pages"])


async def document_words(db: AsyncSession, store: ObjectStore, note: Note) -> dict[str, Any]:
    run = await current_run(db, note)
    if run is None:
        return {"state": WAITING, "pages": [], "unread": 0, "unread_pages": []}
    if run.words_key is None:
        return {"state": run.outcome, "pages": [], "unread": run.pages_skipped, "unread_pages": []}
    stored = stored_words(await store.get(run.words_key))
    return {
        "state": run.outcome,
        "pages": stored.model_dump(mode="json")["pages"],
        "unread": run.pages_skipped,
        "unread_pages": stored.skipped,
    }
