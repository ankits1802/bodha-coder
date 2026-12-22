from __future__ import annotations

from io import BytesIO

from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    ArrayObject,
    DecodedStreamObject,
    DictionaryObject,
    FloatObject,
    NameObject,
    NumberObject,
    PdfObject,
    TextStringObject,
)

PATIENTS = ("ALDER", "BIRCH", "CEDAR", "DOGWOOD")
MARK_BOX = (72, 72, 172, 102)


def scan_of(patient: str) -> bytes:
    return f"SCAN-OF-{patient}".ljust(48, ".").encode()


def _named(**items: PdfObject) -> DictionaryObject:
    return DictionaryObject({NameObject(f"/{key}"): value for key, value in items.items()})


def _stream(data: bytes, **items: PdfObject) -> DecodedStreamObject:
    made = DecodedStreamObject()
    made.set_data(data)
    made.update(_named(**items))
    return made


def _numbers(*values: float) -> ArrayObject:
    return ArrayObject(FloatObject(value) for value in values)


def _picture(patient: str) -> DecodedStreamObject:
    return _stream(
        scan_of(patient),
        Type=NameObject("/XObject"),
        Subtype=NameObject("/Image"),
        Width=NumberObject(4),
        Height=NumberObject(4),
        BitsPerComponent=NumberObject(8),
        ColorSpace=NameObject("/DeviceRGB"),
    )


def _drawing(data: bytes, resources: PdfObject | None = None) -> DecodedStreamObject:
    made = _stream(data, Type=NameObject("/XObject"), Subtype=NameObject("/Form"), BBox=_numbers(0, 0, 200, 50))
    if resources is not None:
        made[NameObject("/Resources")] = resources
    return made


def combined_pdf(*, layers: bool = False, undrawn_mark: bool = False) -> bytes:
    writer = PdfWriter()
    font = writer._add_object(
        _named(Type=NameObject("/Font"), Subtype=NameObject("/Type1"), BaseFont=NameObject("/Helvetica"))
    )
    pictures = _named(**{f"Im{name}": writer._add_object(_picture(name)) for name in PATIENTS})
    shared = writer._add_object(_named(Font=_named(F1=font), XObject=pictures))
    for name in PATIENTS:
        inner = writer._add_object(_drawing(f"/Im{name} Do".encode(), shared))
        pictures[NameObject(f"/Nested{name}")] = inner
    for number, name in enumerate(PATIENTS):
        page = writer.add_blank_page(612, 792)
        text = f"BT /F1 12 Tf 72 700 Td (Patient {name} seen today) Tj ET\n/Nested{name} Do"
        page[NameObject("/Contents")] = writer._add_object(_stream(text.encode()))
        page[NameObject("/Resources")] = shared
        page[NameObject("/Annots")] = ArrayObject()
        if number == 1:
            page.rotate(90)
    first, last = writer.pages[0], writer.pages[-1]
    link = _named(Type=NameObject("/Annot"), Subtype=NameObject("/Link"), Rect=_numbers(*MARK_BOX))
    link[NameObject("/Dest")] = ArrayObject([last.indirect_reference, NameObject("/Fit")])
    stamp = _named(Type=NameObject("/Annot"), Subtype=NameObject("/Stamp"), Rect=_numbers(*MARK_BOX))
    stamp[NameObject("/P")] = first.indirect_reference
    stamp[NameObject("/Contents")] = TextStringObject("comment on DOGWOOD")
    if not undrawn_mark:
        signed = _drawing(b"BT /F1 9 Tf (SIGNED-ELECTRONICALLY) Tj ET", shared)
        stamp[NameObject("/AP")] = _named(N=writer._add_object(signed))
    first[NameObject("/Annots")] = ArrayObject([writer._add_object(link), writer._add_object(stamp)])
    writer.add_metadata({"/Title": "Clinic list with DOGWOOD"})
    writer.add_outline_item("DOGWOOD", 3)
    writer.add_attachment("DOGWOOD.txt", b"DOGWOOD chart")
    if layers:
        writer._root_object[NameObject("/OCProperties")] = _named(OCGs=ArrayObject())
    written = BytesIO()
    writer.write(written)
    return written.getvalue()


def everything_in(pdf: bytes) -> bytes:
    reader = PdfReader(BytesIO(pdf))
    parts = [pdf]
    for number in range(1, int(reader.trailer["/Size"])):
        item = reader.get_object(number)
        parts.append(repr(item).encode())
        if isinstance(item, DictionaryObject) and hasattr(item, "get_data"):
            parts.append(item.get_data())
    return b"\n".join(parts)
