from __future__ import annotations

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.object_store import ObjectStore
from app.adapters.pdf_pages import pdf_layer
from app.adapters.pdf_text import MIN_TEXT_LAYER_CHARS
from app.ai.contracts import PdfLayer, ReviewReport
from app.ai.prompts.context import labelled_addendum
from app.models import Note, NoteText
from app.services.note_texts import current_texts, note_texts

__all__ = ["NoteSource", "joined_text", "layer_text_to_store", "note_source", "text_to_keep"]


@dataclass(frozen=True)
class NoteSource:
    text: str | None
    pdf: bytes
    revision: int | None
    document: str | None = None
    layer: PdfLayer | None = None


async def note_source(db: AsyncSession, note: Note, store: ObjectStore) -> NoteSource:
    texts = await note_texts(db, note.id)
    current = current_texts(texts)
    pdf = await store.get(note.file_key)
    if current and current[0].text.strip():
        written = current[0].text if current[0].source == "document" else None
        return NoteSource(joined_text(current), pdf, current[-1].revision, written)
    layer = await asyncio.to_thread(pdf_layer, pdf)
    if len(layer.text) < MIN_TEXT_LAYER_CHARS:
        return NoteSource(None, pdf, current[-1].revision if current else None, layer=layer)
    if not layer_text_to_store(layer):
        return NoteSource(layer.text, pdf, None, layer.text, layer)
    revision = texts[-1].revision + 1 if texts else 1
    db.add(NoteText(note_id=note.id, revision=revision, source="document", text=layer.text))
    return NoteSource(layer.text, pdf, revision, layer.text)


def layer_text_to_store(layer: PdfLayer) -> str:
    return layer.text if len(layer.text) >= MIN_TEXT_LAYER_CHARS and not layer.scanned else ""


def text_to_keep(source: NoteSource, report: ReviewReport) -> str | None:
    if source.text is None:
        return report.extracted_text
    if source.layer is not None:
        return report.extracted_text or source.text
    return None


def joined_text(texts: Sequence[NoteText]) -> str:
    return "\n\n".join(_labelled(text) for text in texts)


def _labelled(text: NoteText) -> str:
    return text.text if text.source == "document" else labelled_addendum(text.revision, text.text)
