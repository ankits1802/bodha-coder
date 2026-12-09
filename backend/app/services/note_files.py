from __future__ import annotations

import asyncio
from dataclasses import dataclass

from app.adapters.object_store import ObjectStore
from app.adapters.pdf_text import DocumentUnreadable, read_first_page_text
from app.adapters.word_note import DOCX_SUFFIX, DOCX_TYPE, WordRefused, is_word_container, word_note_pdf
from app.core.config import MEGABYTE, get_settings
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
    "NoteFile",
    "ServedDocument",
    "check_pdf",
    "check_size",
    "first_page_text",
    "is_note_file",
    "note_file",
    "read_note_file",
    "served_pdf",
]

PDF_MAGIC = b"%PDF"
PDF_TYPE = "application/pdf"
PDF_SUFFIX = ".pdf"
NOTE_SUFFIXES = (PDF_SUFFIX, DOCX_SUFFIX)
NOTE_FILE_TYPES = (PDF_TYPE, DOCX_TYPE)
ONLY_NOTE_FILES = "only PDF and Word (.docx) files are read"


@dataclass(frozen=True)
class NoteFile:
    pdf: bytes
    original: bytes | None


@dataclass(frozen=True)
class ServedDocument:
    content: bytes
    file_name: str


def is_note_file(name: str, content_type: str = "") -> bool:
    return content_type.strip().lower() in NOTE_FILE_TYPES or name.lower().endswith(NOTE_SUFFIXES)


def note_file(name: str, data: bytes) -> NoteFile:
    check_size(name, data)
    if data.startswith(PDF_MAGIC):
        return NoteFile(data, None)
    if not is_word_container(data):
        raise Invalid(f"{name} is not a PDF or a Word (.docx) file")
    try:
        pdf = word_note_pdf(data)
    except WordRefused as error:
        raise Invalid(f"{name} {error}") from error
    check_pdf(name, pdf)
    return NoteFile(pdf, data)


async def read_note_file(name: str, data: bytes) -> NoteFile:
    return await asyncio.to_thread(note_file, name, data)


def first_page_text(data: bytes) -> str:
    try:
        return read_first_page_text(data)
    except DocumentUnreadable:
        return ""


async def served_pdf(store: ObjectStore, note: Note) -> ServedDocument:
    return ServedDocument(content=await store.get(note.file_key), file_name=f"bodha-note-{note.id[:8]}{PDF_SUFFIX}")


def check_pdf(name: str, data: bytes) -> None:
    if not data.startswith(PDF_MAGIC):
        raise Invalid(f"{name} is not a PDF")
    check_size(name, data)


def check_size(name: str, data: bytes) -> None:
    limit = get_settings().max_upload_mb
    if len(data) > limit * MEGABYTE:
        raise Invalid(f"{name} is larger than {limit} MB")
