from __future__ import annotations

from collections.abc import Iterator, Sequence
from io import BytesIO

from pypdf import PageObject, PdfReader, PdfWriter
from pypdf.generic import (
    ArrayObject,
    DictionaryObject,
    FloatObject,
    NameObject,
    NumberObject,
    PdfObject,
    RectangleObject,
    StreamObject,
)

from app.adapters.pdf_copies import PdfCopies, SplitRefused, direct
from app.adapters.pdf_text import guarded_read, limited_page_texts, opened_pdf

__all__ = ["SplitRefused", "split_pdf"]

HAS_LAYERS = "the PDF has layers that can be hidden"
CHECK_FAILED = "the split file did not match its pages"
UNDRAWN_MARK = "a mark on page {page} has no picture to keep"
NO_PAGE = "the PDF has no page {page}"
LEFT_BEHIND = frozenset({"/Link", "/Popup", "/Text", "/FileAttachment", "/Sound", "/Movie", "/Screen"})
WIDGET, STAMP = "/Widget", "/Stamp"
HIDDEN_FLAGS = 2 | 32
PRINTED = 4
BOXES = ("/MediaBox", "/CropBox")
PAGE = "/Page"


def split_pdf(pdf: bytes, pages: Sequence[int]) -> bytes:
    reader = guarded_read(lambda: opened_pdf(pdf))
    count = guarded_read(lambda: len(reader.pages))
    for number in pages:
        if not 1 <= number <= count:
            raise ValueError(NO_PAGE.format(page=number))
    if not pages or len(set(pages)) != len(pages):
        raise ValueError("a split file takes each of its pages once")
    if guarded_read(lambda: "/OCProperties" in reader.root_object):
        raise SplitRefused(HAS_LAYERS)
    made = guarded_read(lambda: _made(reader, pages))
    if not guarded_read(lambda: _matches(reader, pages, made)):
        raise SplitRefused(CHECK_FAILED)
    return made


def _made(reader: PdfReader, pages: Sequence[int]) -> bytes:
    writer = PdfWriter()
    copies = PdfCopies(writer)
    for number in pages:
        source = reader.pages[number - 1]
        blank = writer.add_blank_page(source.mediabox.width, source.mediabox.height)
        _fill(blank, source, number, copies)
    written = BytesIO()
    writer.write(written)
    return written.getvalue()


def _fill(page: PageObject, source: PageObject, number: int, copies: PdfCopies) -> None:
    for box, shape in zip(BOXES, (source.mediabox, source.cropbox), strict=True):
        page[NameObject(box)] = RectangleObject([float(edge) for edge in shape])
    if source.rotation:
        page[NameObject("/Rotate")] = NumberObject(source.rotation)
    if "/UserUnit" in source:
        page[NameObject("/UserUnit")] = FloatObject(source["/UserUnit"])
    contents = source.get_contents()
    data = contents.get_data() if contents is not None else b""
    resources = direct(source.get_inherited("/Resources", DictionaryObject()))
    page[NameObject("/Resources")] = copies.used_resources([data], resources)
    if "/Group" in source:
        page[NameObject("/Group")] = copies.copied(source["/Group"])
    page[NameObject("/Contents")] = copies.stream(data)
    marks = ArrayObject(_mark(item, copies) for item in _marks(source, number))
    if marks:
        page[NameObject("/Annots")] = marks


def _marks(source: PageObject, number: int) -> Iterator[tuple[DictionaryObject, StreamObject]]:
    for item in direct(source.get("/Annots")) or ():
        mark = direct(item)
        if not isinstance(mark, DictionaryObject) or mark.get("/Subtype") in LEFT_BEHIND:
            continue
        if int(mark.get("/F", 0)) & HIDDEN_FLAGS:
            continue
        drawn = _appearance(mark)
        if drawn is not None:
            yield mark, drawn
        elif mark.get("/Subtype") != WIDGET:
            raise SplitRefused(UNDRAWN_MARK.format(page=number))


def _appearance(mark: DictionaryObject) -> StreamObject | None:
    normal = direct((direct(mark.get("/AP")) or DictionaryObject()).get("/N"))
    if isinstance(normal, StreamObject):
        return normal
    if isinstance(normal, DictionaryObject):
        state = direct(normal.get(mark.get("/AS", "/Off")))
        return state if isinstance(state, StreamObject) else None
    return None


def _mark(item: tuple[DictionaryObject, StreamObject], copies: PdfCopies) -> PdfObject:
    mark, drawn = item
    return copies.added(
        DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Annot"),
                NameObject("/Subtype"): NameObject(STAMP),
                NameObject("/F"): NumberObject(PRINTED),
                NameObject("/Rect"): RectangleObject([float(edge) for edge in direct(mark["/Rect"])]),
                NameObject("/AP"): DictionaryObject({NameObject("/N"): copies.form(drawn, DictionaryObject())}),
            }
        )
    )


def _matches(reader: PdfReader, pages: Sequence[int], made: bytes) -> bool:
    result = opened_pdf(made)
    if len(result.pages) != len(pages) or _loose_pages(result) != len(pages):
        return False
    texts = list(limited_page_texts(result))
    for number, page, text in zip(pages, result.pages, texts, strict=True):
        source = reader.pages[number - 1]
        same_shape = page.rotation == source.rotation and page.mediabox == source.mediabox
        if not same_shape or page.cropbox != source.cropbox or text != source.extract_text():
            return False
    return True


def _loose_pages(result: PdfReader) -> int:
    found = 0
    for number in range(1, int(result.trailer["/Size"])):
        item = result.get_object(number)
        if isinstance(item, DictionaryObject) and item.get("/Type") == PAGE:
            found += 1
    return found
