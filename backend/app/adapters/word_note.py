from __future__ import annotations

import io
import re
import zipfile
from collections.abc import Iterable, Iterator
from itertools import pairwise
from typing import Literal

from lxml import etree
from reportlab.platypus.doctemplate import LayoutError

from app.adapters.note_pdf import NOTE_TITLE
from app.adapters.note_types import DOCX_SUFFIX, DOCX_TYPE
from app.adapters.pdf_writer import PdfBlock, PdfDocument, PdfPageBreak, PdfTable, PdfText, render_pdf
from app.adapters.safe_xml import UnsafeXml, parse_xml, tag

__all__ = [
    "DOCX_SUFFIX",
    "DOCX_TYPE",
    "MAX_UNPACKED_BYTES",
    "WordRefused",
    "is_word_container",
    "word_note_blocks",
    "word_note_pdf",
]

ZIP_MAGIC = b"PK\x03\x04"
CFB_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
ENCRYPTED_STREAM = "EncryptedPackage".encode("utf-16-le")
CONTENT_TYPES_PART = "[content_types].xml"
MAIN_PART = "word/document.xml"
MACRO_PART = "word/vbaproject.bin"
MAIN_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
MACRO_TYPES = frozenset(
    {
        "application/vnd.ms-word.document.macroenabled.main+xml",
        "application/vnd.ms-word.template.macroenabledtemplate.main+xml",
        "application/vnd.ms-office.vbaproject",
    }
)
EDGE_PART = re.compile(r"^word/(?P<kind>header|footer)(?P<number>\d{0,4})\.xml$")
MAX_PARTS = 2_000
MAX_UNPACKED_BYTES = 64 * 1024 * 1024
MAX_XML_PART_BYTES = 16 * 1024 * 1024
ENCRYPTED_ENTRY = 0x1
CELL_SEPARATOR = " | "

PACKAGE = "http://schemas.openxmlformats.org/package/2006/content-types"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
PARAGRAPH, TABLE, ROW, CELL = tag(W, "p"), tag(W, "tbl"), tag(W, "tr"), tag(W, "tc")
TEXT, TAB, BREAK, CARRIAGE, HYPHEN = tag(W, "t"), tag(W, "tab"), tag(W, "br"), tag(W, "cr"), tag(W, "noBreakHyphen")
PROPERTIES = ("pPr", "rPr", "tblPr", "trPr", "tcPr")
SKIPPED = frozenset({*(tag(W, name) for name in PROPERTIES), tag(MC, "Fallback")})
SECTION, SECTION_CHANGE, SECTION_TYPE = tag(W, "sectPr"), tag(W, "sectPrChange"), tag(W, "type")
PARAGRAPH_PROPERTIES, STARTS_PAGE = tag(W, "pPr"), tag(W, "pageBreakBefore")
RUN, TYPE, VALUE = tag(W, "r"), tag(W, "type"), tag(W, "val")
SAME_PAGE_SECTIONS = ("continuous", "nextColumn")
SWITCHED_OFF = ("0", "false", "off")
PAGE_START = "\f"
MARKS = {TAB: "\t", BREAK: "\n", CARRIAGE: "\n", HYPHEN: "-"}
READABLE = str.maketrans({"≥": ">=", "≤": "<=", "→": "->", "←": "<-", " ": " ", " ": " "})

NOT_WORD = "is not a Word (.docx) document"
OLDER_OFFICE = "is an older Office file such as .doc; save it as .docx or PDF"
PROTECTED = "is password protected; save it without a password"
MACROS = "contains macros; save it as a plain .docx"
TOO_LARGE = "is too large once unpacked"
NO_TEXT = "has no text"

Tone = Literal["body", "secondary"]


class WordRefused(ValueError):
    pass


class _Package:
    def __init__(self, archive: zipfile.ZipFile) -> None:
        self.archive = archive
        self.names = {entry.filename.lower(): entry for entry in archive.infolist()}
        self.budget = MAX_UNPACKED_BYTES

    def xml(self, name: str) -> etree._Element:
        entry = self.names.get(name.lower())
        if entry is None:
            raise WordRefused(NOT_WORD)
        data = self._read(entry)
        try:
            return parse_xml(data, max_bytes=MAX_XML_PART_BYTES)
        except UnsafeXml as error:
            raise WordRefused(NOT_WORD) from error

    def _read(self, entry: zipfile.ZipInfo) -> bytes:
        limit = min(MAX_XML_PART_BYTES, self.budget)
        try:
            with self.archive.open(entry) as stream:
                data = stream.read(limit + 1)
        except (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError, OSError) as error:
            raise WordRefused(NOT_WORD) from error
        if len(data) > limit:
            raise WordRefused(TOO_LARGE)
        self.budget -= len(data)
        return data


def is_word_container(data: bytes) -> bool:
    return data.startswith(ZIP_MAGIC) or data.startswith(CFB_MAGIC)


def word_note_pdf(data: bytes) -> bytes:
    blocks = word_note_blocks(data)
    try:
        return _render(blocks)
    except LayoutError:
        return _render(tuple(_flattened(block) for block in blocks))


def word_note_blocks(data: bytes) -> tuple[PdfBlock, ...]:
    with _opened(data) as archive:
        _check_entries(archive.infolist())
        package = _Package(archive)
        _check_content_types(package.xml(CONTENT_TYPES_PART))
        body = _body(package.xml(MAIN_PART))
        _mark_page_starts(body)
        headers, footers = _edges(package)
    blocks = (*headers, *_without_empty_pages(_blocks(body, "body")), *footers)
    if not any(_has_text(block) for block in blocks):
        raise WordRefused(NO_TEXT)
    return blocks


def _render(blocks: tuple[PdfBlock, ...]) -> bytes:
    return render_pdf(PdfDocument(title=NOTE_TITLE, footer=NOTE_TITLE, blocks=blocks, reproducible=True))


def _opened(data: bytes) -> zipfile.ZipFile:
    if data.startswith(CFB_MAGIC):
        raise WordRefused(PROTECTED if ENCRYPTED_STREAM in data else OLDER_OFFICE)
    if not data.startswith(ZIP_MAGIC):
        raise WordRefused(NOT_WORD)
    try:
        return zipfile.ZipFile(io.BytesIO(data))
    except (zipfile.BadZipFile, zipfile.LargeZipFile, ValueError, EOFError) as error:
        raise WordRefused(NOT_WORD) from error


def _check_entries(entries: list[zipfile.ZipInfo]) -> None:
    if len(entries) > MAX_PARTS or sum(entry.file_size for entry in entries) > MAX_UNPACKED_BYTES:
        raise WordRefused(TOO_LARGE)
    if any(entry.flag_bits & ENCRYPTED_ENTRY for entry in entries):
        raise WordRefused(PROTECTED)
    names = {entry.filename.lower() for entry in entries}
    if MACRO_PART in names:
        raise WordRefused(MACROS)
    if CONTENT_TYPES_PART not in names or MAIN_PART not in names:
        raise WordRefused(NOT_WORD)


def _check_content_types(root: etree._Element) -> None:
    if any(str(item.get("ContentType", "")).lower() in MACRO_TYPES for item in root):
        raise WordRefused(MACROS)
    overrides = root.iter(tag(PACKAGE, "Override"))
    main = next((item for item in overrides if str(item.get("PartName", "")).lower() == f"/{MAIN_PART}"), None)
    if main is None or str(main.get("ContentType", "")).lower() != MAIN_TYPE:
        raise WordRefused(NOT_WORD)


def _body(root: etree._Element) -> etree._Element:
    body = root.find(tag(W, "body"))
    if root.tag != tag(W, "document") or body is None:
        raise WordRefused(NOT_WORD)
    return body


def _edges(package: _Package) -> tuple[tuple[PdfBlock, ...], tuple[PdfBlock, ...]]:
    parts = sorted(
        (found["kind"], int(found["number"] or 0), name)
        for name in package.names
        if (found := EDGE_PART.fullmatch(name)) is not None
    )
    seen: set[str] = set()
    headers: list[PdfBlock] = []
    footers: list[PdfBlock] = []
    for kind, _, name in parts:
        for block in _blocks(package.xml(name), "secondary"):
            if _has_text(block) and repr(block) not in seen:
                seen.add(repr(block))
                (headers if kind == "header" else footers).append(block)
    return tuple(headers), tuple(footers)


def _blocks(container: etree._Element, tone: Tone) -> list[PdfBlock]:
    found: list[PdfBlock] = []
    for element in _content(container, (PARAGRAPH, TABLE)):
        if element.tag == PARAGRAPH:
            found += _paragraph(element, tone)
        else:
            found += _table(element, tone)
    return found


def _paragraph(element: etree._Element, tone: Tone) -> list[PdfBlock]:
    found: list[PdfBlock] = []
    for number, text in enumerate(_page_texts(element)):
        if number:
            found.append(PdfPageBreak())
        if text:
            found.append(PdfText(text, tone))
    return found


def _mark_page_starts(body: etree._Element) -> None:
    sections = [item for item in body.iter(SECTION) if item.getparent().tag != SECTION_CHANGE]
    for ended, started in pairwise(sections):
        kind = started.find(SECTION_TYPE)
        paragraph = ended.getparent().getparent()
        if (kind is None or kind.get(VALUE) not in SAME_PAGE_SECTIONS) and paragraph.tag == PARAGRAPH:
            paragraph.append(_page_break())
    for paragraph in list(body.iter(PARAGRAPH)):
        starts = paragraph.find(f"{PARAGRAPH_PROPERTIES}/{STARTS_PAGE}")
        if starts is not None and starts.get(VALUE) not in SWITCHED_OFF:
            paragraph.insert(0, _page_break())


def _page_break() -> etree._Element:
    run = etree.Element(RUN)
    etree.SubElement(run, BREAK).set(TYPE, "page")
    return run


def _without_empty_pages(blocks: Iterable[PdfBlock]) -> list[PdfBlock]:
    kept: list[PdfBlock] = []
    waiting = False
    for block in blocks:
        if isinstance(block, PdfPageBreak):
            waiting = bool(kept)
            continue
        if waiting:
            kept.append(PdfPageBreak())
        kept.append(block)
        waiting = False
    return kept


def _content(container: etree._Element, wanted: tuple[str, ...]) -> Iterator[etree._Element]:
    for child in container:
        if not isinstance(child.tag, str) or child.tag in SKIPPED:
            continue
        if child.tag in wanted:
            yield child
        else:
            yield from _content(child, wanted)


def _page_texts(paragraph: etree._Element) -> list[str]:
    return [text.strip() for text in "".join(_pieces(paragraph)).translate(READABLE).split(PAGE_START)]


def _paragraph_text(paragraph: etree._Element) -> str:
    return "\n".join(_page_texts(paragraph)).strip()


def _pieces(element: etree._Element) -> Iterator[str]:
    for child in element:
        if isinstance(child.tag, str) and child.tag not in SKIPPED:
            yield _piece(child)


def _piece(child: etree._Element) -> str:
    if child.tag == TEXT:
        return child.text or ""
    if child.tag == BREAK and child.get(TYPE) == "page":
        return PAGE_START
    if child.tag in MARKS:
        return MARKS[child.tag]
    inner = "".join(_pieces(child))
    return f"\n{inner}\n" if child.tag == PARAGRAPH else inner


def _table(table: etree._Element, tone: Tone) -> list[PdfBlock]:
    rows = [_row(row) for row in _content(table, (ROW,))]
    kept = [row for row in rows if any(cell.strip() for cell in row)]
    width = max((len(row) for row in kept), default=0)
    if width <= 1:
        return [PdfText(cell, tone) for row in kept for cell in row if cell.strip()]
    padded = [(*row, *([""] * (width - len(row)))) for row in kept]
    return [PdfTable(columns=padded[0], rows=tuple(padded[1:]))]


def _row(row: etree._Element) -> tuple[str, ...]:
    return tuple(_cell_text(cell) for cell in _content(row, (CELL,)))


def _cell_text(cell: etree._Element) -> str:
    lines: list[str] = []
    for element in _content(cell, (PARAGRAPH, TABLE)):
        if element.tag == PARAGRAPH:
            lines.append(_paragraph_text(element))
        else:
            lines += [CELL_SEPARATOR.join(_row(row)) for row in _content(element, (ROW,))]
    return "\n".join(line for line in lines if line.strip())


def _flattened(block: PdfBlock) -> PdfBlock:
    if not isinstance(block, PdfTable):
        return block
    lines = [CELL_SEPARATOR.join(cell for cell in row if cell) for row in (block.columns, *block.rows)]
    return PdfText("\n".join(line for line in lines if line))


def _has_text(block: PdfBlock) -> bool:
    if isinstance(block, PdfText):
        return bool(block.text.strip())
    if isinstance(block, PdfTable):
        return any(cell.strip() for row in (block.columns, *block.rows) for cell in row)
    return False
