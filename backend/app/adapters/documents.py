from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.adapters.document_frames import Frame
from app.adapters.document_process import Work, document_pool
from app.adapters.pdf_pages import PdfPages
from app.ai.contracts import PdfLayer
from app.core.deadlines import Deadline

__all__ = ["page_count", "page_pdf", "page_texts", "pdf_layer", "pdf_pages", "text_pdf", "word_pdf"]


async def word_pdf(data: bytes, *, until: Deadline | None = None) -> bytes:
    return (await _run("word_pdf", data, until=until)).blobs[0]


async def text_pdf(text: str, *, html: bool = False) -> bytes:
    return (await _run("text_pdf", text.encode("utf-8", "surrogatepass"), {"html": html})).blobs[0]


async def page_texts(pdf: bytes, *, until: Deadline | None = None) -> tuple[str, ...]:
    return tuple((await _run("page_texts", pdf, until=until)).message["value"])


async def pdf_layer(pdf: bytes, *, until: Deadline | None = None) -> PdfLayer:
    found = (await _run("pdf_layer", pdf, until=until)).message["value"]
    return PdfLayer(tuple(found["pages"]), tuple(found["scanned"]))


async def pdf_pages(pdf: bytes) -> PdfPages:
    found = (await _run("pdf_pages", pdf)).message["value"]
    return PdfPages(found["count"], tuple(found["without_text"]))


async def page_pdf(pdf: bytes, number: int) -> bytes:
    return (await _run("page_pdf", pdf, {"number": number})).blobs[0]


async def page_count(pdf: bytes) -> int:
    return (await _run("page_count", pdf)).message["value"]


async def _run(
    task: str, data: bytes, options: Mapping[str, Any] | None = None, *, until: Deadline | None = None
) -> Frame:
    return await document_pool().run(Work(task, data, options or {}), until=until)
