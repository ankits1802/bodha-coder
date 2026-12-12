from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO

from pypdf import DocumentInformation, PdfReader
from pypdf.errors import PdfReadError

MIN_TEXT_LAYER_CHARS = 100
UNREADABLE = "the file is not a readable PDF"
TITLE, PRODUCER, CREATOR = "Title", "Producer", "Creator"


class DocumentUnreadable(ValueError):
    pass


class DocumentProtected(DocumentUnreadable):
    pass


@dataclass(frozen=True)
class DocumentText:
    text: str
    pages: int

    @property
    def has_text_layer(self) -> bool:
        return len(self.text) >= MIN_TEXT_LAYER_CHARS


@dataclass(frozen=True)
class DocumentPages:
    pages: tuple[str, ...]
    info: dict[str, str]

    @property
    def has_text_layer(self) -> bool:
        return DocumentText("\n".join(self.pages).strip(), len(self.pages)).has_text_layer


def read_pdf_text(pdf: bytes) -> DocumentText:
    try:
        reader = opened_pdf(pdf)
        text = "\n".join(_page_texts(reader)).strip()
    except PdfReadError as error:
        raise DocumentUnreadable(UNREADABLE) from error
    return DocumentText(text, len(reader.pages))


def read_pdf_pages(pdf: bytes) -> DocumentPages:
    try:
        reader = opened_pdf(pdf)
        return DocumentPages(tuple(_page_texts(reader)), _info(reader.metadata))
    except PdfReadError as error:
        raise DocumentUnreadable(UNREADABLE) from error


def read_first_page_text(pdf: bytes) -> str:
    try:
        reader = opened_pdf(pdf)
        return (reader.pages[0].extract_text() or "").strip() if reader.pages else ""
    except PdfReadError as error:
        raise DocumentUnreadable(UNREADABLE) from error


def opened_pdf(pdf: bytes) -> PdfReader:
    reader = PdfReader(BytesIO(pdf))
    if reader.is_encrypted:
        raise DocumentProtected("the PDF is password protected")
    return reader


def _page_texts(reader: PdfReader) -> list[str]:
    return [page.extract_text() or "" for page in reader.pages]


def _info(metadata: DocumentInformation | None) -> dict[str, str]:
    if metadata is None:
        return {}
    fields = {TITLE: metadata.title, PRODUCER: metadata.producer, CREATOR: metadata.creator}
    return {name: value.strip() for name, value in fields.items() if isinstance(value, str) and value.strip()}
