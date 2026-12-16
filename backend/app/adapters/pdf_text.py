from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from io import BytesIO

from pypdf import PasswordType, PdfReader
from pypdf.errors import PyPdfError

MIN_TEXT_LAYER_CHARS = 100
UNREADABLE = "the file is not a readable PDF"
PROTECTED = "the PDF is password protected"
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


def read_pdf_text(pdf: bytes) -> DocumentText:
    return guarded_read(lambda: _document_text(opened_pdf(pdf)))


def read_page_texts(pdf: bytes) -> tuple[str, ...]:
    return guarded_read(lambda: tuple(_page_texts(opened_pdf(pdf))))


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


def _page_texts(reader: PdfReader) -> list[str]:
    return [page.extract_text() or "" for page in reader.pages]
