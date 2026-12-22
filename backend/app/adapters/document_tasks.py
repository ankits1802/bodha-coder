from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from typing import Any

from app.adapters.document_frames import Frame
from app.adapters.mail_message import read_attachments, read_head
from app.adapters.note_pdf import html_text, text_note_pdf
from app.adapters.pdf_pages import page_count, page_pdf, pdf_layer, pdf_pages
from app.adapters.pdf_split import SplitRefused, split_pdf
from app.adapters.pdf_text import (
    DocumentProtected,
    DocumentTooLarge,
    DocumentTooLong,
    DocumentUnreadable,
    read_page_texts,
)
from app.adapters.word_note import WordRefused, word_note_pdf

__all__ = ["FAILED", "REFUSALS", "TASKS", "Task", "answer_to"]

Options = Mapping[str, Any]
FAILED = "failed"
REFUSALS: dict[str, type[Exception]] = {
    "word_refused": WordRefused,
    "protected": DocumentProtected,
    "too_long": DocumentTooLong,
    "too_large": DocumentTooLarge,
    "split_refused": SplitRefused,
    "unreadable": DocumentUnreadable,
    "invalid": ValueError,
}


@dataclass(frozen=True)
class Answer:
    value: Any = None
    blobs: tuple[bytes, ...] = ()


Task = Callable[[bytes, Options], Answer]


def _word_pdf(data: bytes, _: Options) -> Answer:
    try:
        return Answer(blobs=(word_note_pdf(data),))
    except WordRefused:
        raise
    except ValueError as error:
        raise DocumentUnreadable("the Word file could not be set into a PDF") from error


def _text_pdf(data: bytes, options: Options) -> Answer:
    text = data.decode("utf-8", "surrogatepass")
    return Answer(blobs=(text_note_pdf(html_text(text) if options["html"] else text),))


def _mail_head(data: bytes, _: Options) -> Answer:
    try:
        return Answer(asdict(read_head(data)))
    except ValueError as error:
        raise DocumentUnreadable("the message's headers could not be read") from error


def _mail_files(data: bytes, _: Options) -> Answer:
    try:
        found = read_attachments(data)
    except ValueError as error:
        raise DocumentUnreadable("the message could not be read") from error
    return Answer([[item.name, item.content_type] for item in found], tuple(item.data for item in found))


TASKS: dict[str, Task] = {
    "word_pdf": _word_pdf,
    "text_pdf": _text_pdf,
    "page_texts": lambda data, _: Answer(read_page_texts(data)),
    "pdf_layer": lambda data, _: Answer(asdict(pdf_layer(data))),
    "pdf_pages": lambda data, _: Answer(asdict(pdf_pages(data))),
    "page_pdf": lambda data, options: Answer(blobs=(page_pdf(data, options["number"]),)),
    "split_pdf": lambda data, options: Answer(blobs=(split_pdf(data, options["pages"]),)),
    "mail_head": _mail_head,
    "mail_files": _mail_files,
    "page_count": lambda data, _: Answer(page_count(data)),
}


def answer_to(frame: Frame) -> Frame:
    task = TASKS[frame.message["task"]]
    try:
        found = task(frame.blobs[0], frame.message["options"])
    except MemoryError:
        return _refusal("too_large", "the file needs too much memory to read")
    except Exception as error:
        kind = next((name for name, refused in REFUSALS.items() if isinstance(error, refused)), FAILED)
        return _refusal(kind, type(error).__name__ if kind == FAILED else str(error))
    return Frame({"value": found.value}, found.blobs)


def _refusal(kind: str, words: str) -> Frame:
    return Frame({"refused": kind, "words": words})
