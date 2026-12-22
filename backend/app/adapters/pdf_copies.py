from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from typing import Any

from pypdf import PdfWriter
from pypdf.generic import (
    ArrayObject,
    ContentStream,
    DecodedStreamObject,
    DictionaryObject,
    EncodedStreamObject,
    IndirectObject,
    NameObject,
    PdfObject,
    StreamObject,
)

from app.adapters.pdf_text import DocumentUnreadable

__all__ = ["PdfCopies", "SplitRefused", "direct"]

LINKS_ELSEWHERE = frozenset(
    {"/Parent", "/StructParent", "/StructParents", "/Metadata", "/PieceInfo", "/AF", "/OPI", "/Ref", "/LastModified"}
)
NEVER_COPIED = frozenset({"/Page", "/Pages", "/Catalog", "/OCG", "/OCMD", "/Filespec", "/EmbeddedFile", "/StructElem"})
LEADS_ELSEWHERE = "the page draws something that leads to the rest of the file"
NAMED_BY = {
    b"Do": "/XObject",
    b"Tf": "/Font",
    b"gs": "/ExtGState",
    b"cs": "/ColorSpace",
    b"CS": "/ColorSpace",
    b"scn": "/Pattern",
    b"SCN": "/Pattern",
    b"sh": "/Shading",
    b"BDC": "/Properties",
    b"DP": "/Properties",
}
INLINE_IMAGE = b"INLINE IMAGE"
INLINE_COLORS = ("/CS", "/ColorSpace")
COLORS, OBJECTS = "/ColorSpace", "/XObject"
DEFAULT_COLORS = ("/DefaultGray", "/DefaultRGB", "/DefaultCMYK")
REWRITTEN = frozenset({"/Resources", "/Length", "/Filter", "/DecodeParms"})


class SplitRefused(DocumentUnreadable):
    pass


def direct(value: Any) -> Any:
    return value.get_object() if isinstance(value, PdfObject) else value


class PdfCopies:
    def __init__(self, writer: PdfWriter) -> None:
        self._writer = writer
        self._made: dict[tuple[int, int], IndirectObject] = {}
        self._copying: set[tuple[int, int]] = set()

    def added(self, item: PdfObject) -> IndirectObject:
        return self._writer._add_object(item)

    def stream(self, data: bytes) -> IndirectObject:
        plain = DecodedStreamObject()
        plain.set_data(data)
        return self.added(plain.flate_encode())

    def copied(self, value: Any) -> PdfObject:
        if isinstance(value, IndirectObject):
            return self._copied_once(value)
        if isinstance(value, ArrayObject):
            return ArrayObject(self.copied(item) for item in value)
        if isinstance(value, StreamObject):
            return self._copied_stream(value)
        if isinstance(value, DictionaryObject):
            return self._copied_dictionary(value)
        return value

    def used_resources(self, streams: Iterable[bytes], resources: Mapping[str, Any]) -> DictionaryObject:
        kept = DictionaryObject()
        used = {name for data in streams for name in _names_used(data)}
        used |= {(COLORS, name) for name in DEFAULT_COLORS}
        for kind, name in sorted(used):
            held = direct(resources.get(kind))
            if not isinstance(held, DictionaryObject) or name not in held:
                continue
            into = kept.setdefault(NameObject(kind), DictionaryObject())
            into[NameObject(name)] = self._resource(kind, held.raw_get(name), resources)
        return kept

    def form(self, drawn: StreamObject, around: Mapping[str, Any]) -> IndirectObject:
        data = drawn.get_data()
        resources = direct(drawn["/Resources"]) if "/Resources" in drawn else around
        plain = DecodedStreamObject()
        plain.set_data(data)
        made = plain.flate_encode()
        for key, value in drawn.items():
            if key not in REWRITTEN and key not in LINKS_ELSEWHERE:
                made[NameObject(key)] = self.copied(value)
        made[NameObject("/Resources")] = self.used_resources([data], resources)
        return self.added(made)

    def _resource(self, kind: str, held: Any, resources: Mapping[str, Any]) -> PdfObject:
        item = direct(held)
        if kind == OBJECTS and _draws(item) and "/Resources" not in item:
            return self.form(item, resources)
        return self.copied(held)

    def _copied_once(self, reference: IndirectObject) -> PdfObject:
        key = (reference.idnum, reference.generation)
        if key in self._copying:
            raise SplitRefused(LEADS_ELSEWHERE)
        if key not in self._made:
            self._copying.add(key)
            made = self.copied(reference.get_object())
            self._copying.discard(key)
            self._made[key] = made if isinstance(made, IndirectObject) else self.added(made)
        return self._made[key]

    def _copied_stream(self, stream: StreamObject) -> PdfObject:
        if _draws(stream):
            return self.form(stream, DictionaryObject())
        made = EncodedStreamObject() if "/Filter" in stream else DecodedStreamObject()
        made._data = stream._data
        for key, value in self._entries(stream):
            if key != "/Length":
                made[key] = value
        return self.added(made)

    def _copied_dictionary(self, item: DictionaryObject) -> DictionaryObject:
        made = DictionaryObject(self._entries(item))
        if "/CharProcs" in item and "/Resources" in item:
            drawn = [direct(glyph).get_data() for glyph in direct(item["/CharProcs"]).values()]
            made[NameObject("/Resources")] = self.used_resources(drawn, direct(item["/Resources"]))
        return made

    def _entries(self, item: DictionaryObject) -> Iterator[tuple[NameObject, PdfObject]]:
        if direct(item.get("/Type")) in NEVER_COPIED:
            raise SplitRefused(LEADS_ELSEWHERE)
        for key in item:
            if key not in LINKS_ELSEWHERE and not (key == "/Resources" and "/CharProcs" in item):
                yield NameObject(key), self.copied(item.raw_get(key))


def _draws(item: Any) -> bool:
    return isinstance(item, StreamObject) and (item.get("/Subtype") == "/Form" or item.get("/PatternType") == 1)


def _names_used(data: bytes) -> Iterator[tuple[str, str]]:
    content = DecodedStreamObject()
    content.set_data(data)
    for operands, operator in ContentStream(content, None).operations:
        if operator == INLINE_IMAGE:
            settings = operands["settings"]
            yield from ((COLORS, str(settings[key])) for key in INLINE_COLORS if key in settings)
            continue
        kind = NAMED_BY.get(operator)
        named = [str(operand) for operand in operands if isinstance(operand, NameObject)] if kind else []
        if kind and named:
            yield kind, named[-1]
