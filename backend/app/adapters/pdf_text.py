from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from io import BytesIO

from pypdf import DocumentInformation, PasswordType, PdfReader
from pypdf.errors import PyPdfError

MIN_TEXT_LAYER_CHARS = 100
UNREADABLE = "the file is not a readable PDF"
PROTECTED = "the PDF is password protected"
TITLE, PRODUCER, CREATOR = "Title", "Producer", "Creator"
NO_PASSWORD = ""
BROKEN_PDF = (
    PyPdfError,
    ArithmeticError,
    AttributeError,
    IndexError,
    KeyError,
    NotImplementedError,
    RecursionError,
    TypeError,
    ValueError,
)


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
    return guarded_read(lambda: _document_text(opened_pdf(pdf)))


def read_pdf_pages(pdf: bytes) -> DocumentPages:
    return guarded_read(lambda: _document_pages(opened_pdf(pdf)))


def read_first_page_text(pdf: bytes) -> str:
    return guarded_read(lambda: _first_page_text(opened_pdf(pdf)))


def opened_pdf(pdf: bytes) -> PdfReader:
    reader = PdfReader(BytesIO(pdf))
    if reader.is_encrypted and not _opens_without_password(reader):
        raise DocumentProtected(PROTECTED)
    return reader


def guarded_read[T](read: Callable[[], T]) -> T:
    try:
        return read()
    except DocumentUnreadable:
        raise
    except BROKEN_PDF as error:
        raise DocumentUnreadable(UNREADABLE) from error


def _opens_without_password(reader: PdfReader) -> bool:
    try:
        return reader.decrypt(NO_PASSWORD) != PasswordType.NOT_DECRYPTED
    except BROKEN_PDF:
        return False


def _document_text(reader: PdfReader) -> DocumentText:
    return DocumentText("\n".join(_page_texts(reader)).strip(), len(reader.pages))


def _document_pages(reader: PdfReader) -> DocumentPages:
    return DocumentPages(tuple(_page_texts(reader)), _info(reader.metadata))


def _first_page_text(reader: PdfReader) -> str:
    return (reader.pages[0].extract_text() or "").strip() if reader.pages else ""


def _page_texts(reader: PdfReader) -> list[str]:
    return [page.extract_text() or "" for page in reader.pages]


def _info(metadata: DocumentInformation | None) -> dict[str, str]:
    if metadata is None:
        return {}
    fields = {TITLE: metadata.title, PRODUCER: metadata.producer, CREATOR: metadata.creator}
    return {name: value.strip() for name, value in fields.items() if isinstance(value, str) and value.strip()}
