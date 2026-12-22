from __future__ import annotations

import math
from dataclasses import dataclass

from app.adapters import documents
from app.adapters.note_types import (
    DOCX_SUFFIX,
    DOCX_TYPE,
    NOTE_FILE_TYPES,
    NOTE_SUFFIXES,
    PDF_SUFFIX,
    PDF_TYPE,
    is_note_file,
)
from app.adapters.object_store import ObjectStore
from app.adapters.pdf_text import (
    DocumentProtected,
    DocumentTooLarge,
    DocumentTooLong,
    DocumentTooSlow,
    DocumentUnreadable,
)
from app.adapters.word_note import WordRefused, is_word_container
from app.core.config import MEGABYTE, get_settings
from app.core.deadlines import Deadline
from app.core.errors import Invalid
from app.models import Note

__all__ = [
    "DOCX_SUFFIX",
    "DOCX_TYPE",
    "NOTE_FILE_TYPES",
    "NOTE_SUFFIXES",
    "ONLY_NOTE_FILES",
    "PDF_MAGIC",
    "PDF_SUFFIX",
    "PDF_TYPE",
    "REQUEST_READING_SECONDS",
    "NoteFile",
    "ServedDocument",
    "check_pdf",
    "check_size",
    "is_note_file",
    "megabytes",
    "page_texts",
    "readable_page_texts",
    "read_note_file",
    "served_pdf",
]

PDF_MAGIC = b"%PDF"
ONLY_NOTE_FILES = "only PDF and Word (.docx) files are read"
PDF_PROTECTED = "is password protected; save it without a password"
PDF_UNREADABLE = "is not a readable PDF"
WORD_UNREADABLE = "is not a readable Word (.docx) file"
REFUSED_WORDS = {
    DocumentProtected: PDF_PROTECTED,
    DocumentTooLong: "is too long to read",
    DocumentTooSlow: "takes too long to read",
    DocumentTooLarge: "needs too much memory to read",
}
REQUEST_READING_SECONDS = 180
TENTHS = 10


@dataclass(frozen=True)
class NoteFile:
    pdf: bytes
    original: bytes | None


@dataclass(frozen=True)
class ServedDocument:
    content: bytes
    file_name: str


async def read_note_file(name: str, data: bytes, *, until: Deadline | None = None) -> NoteFile:
    check_size(name, data)
    if data.startswith(PDF_MAGIC):
        return NoteFile(data, None)
    if not is_word_container(data):
        raise Invalid(f"{name} is not a PDF or a Word (.docx) file")
    try:
        pdf = await documents.word_pdf(data, until=until)
    except WordRefused as error:
        raise Invalid(f"{name} {error}") from error
    except DocumentUnreadable as error:
        raise Invalid(f"{name} {REFUSED_WORDS.get(type(error), WORD_UNREADABLE)}") from error
    _check_word_pdf(name, data, pdf)
    return NoteFile(pdf, data)


async def page_texts(data: bytes, *, until: Deadline | None = None) -> tuple[str, ...]:
    try:
        return await documents.page_texts(data, until=until)
    except DocumentUnreadable:
        return ()


async def readable_page_texts(name: str, data: bytes, *, until: Deadline | None = None) -> tuple[str, ...]:
    try:
        return await documents.page_texts(data, until=until)
    except DocumentUnreadable as error:
        raise Invalid(f"{name} {REFUSED_WORDS.get(type(error), PDF_UNREADABLE)}") from error


async def served_pdf(store: ObjectStore, note: Note) -> ServedDocument:
    return ServedDocument(content=await store.get(note.file_key), file_name=f"bodha-note-{note.id[:8]}{PDF_SUFFIX}")


def check_pdf(name: str, data: bytes) -> None:
    if not data.startswith(PDF_MAGIC):
        raise Invalid(f"{name} is not a PDF")
    check_size(name, data)


def check_size(name: str, data: bytes) -> None:
    limit = get_settings().max_upload_mb
    if len(data) > limit * MEGABYTE:
        raise Invalid(f"{name} is too large: {megabytes(len(data))}, limit {limit} MB")


def _check_word_pdf(name: str, original: bytes, pdf: bytes) -> None:
    if not pdf.startswith(PDF_MAGIC):
        raise Invalid(f"{name} is not a PDF")
    limit = get_settings().max_upload_mb
    if len(pdf) > limit * MEGABYTE:
        sizes = f"{megabytes(len(original))}, {megabytes(len(pdf))} as a PDF"
        raise Invalid(f"{name} is too large: {sizes}, limit {limit} MB")


def megabytes(size: int) -> str:
    tenths = math.ceil(size * TENTHS / MEGABYTE)
    whole, part = divmod(tenths, TENTHS)
    return f"{whole} MB" if part == 0 else f"{whole}.{part} MB"
