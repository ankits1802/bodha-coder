from __future__ import annotations

from typing import Annotated, Protocol

from pydantic import BaseModel, ConfigDict, Field

from app.adapters import documents
from app.adapters.pdf_text import DocumentUnreadable
from app.core.errors import Invalid, Unavailable

__all__ = [
    "MAX_PAGE_BYTES",
    "OcrRefused",
    "OcrUnavailable",
    "OcrWord",
    "PageLines",
    "PageReader",
    "check_page_pdf",
    "page_text",
]

MAX_PAGE_BYTES = 10_000_000

Fraction = Annotated[float, Field(ge=0, le=1)]


class OcrUnavailable(Unavailable):
    pass


class OcrRefused(Invalid):
    pass


class OcrWord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    text: str = Field(min_length=1)
    left: Fraction
    top: Fraction
    width: Fraction
    height: Fraction


PageLines = tuple[tuple[OcrWord, ...], ...]


class PageReader(Protocol):
    @property
    def name(self) -> str: ...

    async def read_page(self, page_pdf: bytes) -> PageLines: ...


async def check_page_pdf(page_pdf: bytes) -> None:
    if len(page_pdf) > MAX_PAGE_BYTES:
        raise OcrRefused(f"a page over {MAX_PAGE_BYTES} bytes is not read")
    try:
        pages = await documents.page_count(page_pdf)
    except DocumentUnreadable as error:
        raise OcrRefused("the page is not a readable PDF") from error
    if pages != 1:
        raise OcrRefused(f"one page is read at a time, not {pages}")


def page_text(lines: PageLines) -> str:
    return "\n".join(" ".join(word.text for word in line) for line in lines)
