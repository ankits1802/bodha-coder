from __future__ import annotations

import io
import zipfile
from collections.abc import Mapping, Sequence
from xml.sax.saxutils import escape

DOCX_MAIN_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
DOCM_MAIN_TYPE = "application/vnd.ms-word.document.macroEnabled.main+xml"
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
LEGACY_DOC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 504 + "WordDocument".encode("utf-16-le")
PROTECTED_DOCX = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 504 + "EncryptedPackage".encode("utf-16-le")

Block = str | Sequence[Sequence[str]]


TAB_STOPS = '<w:pPr><w:tabs><w:tab w:val="left" w:pos="720"/></w:tabs></w:pPr>'
XML_DECLARATION = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'


def paragraph(text: str) -> str:
    return f'<w:p>{TAB_STOPS}<w:r><w:t xml:space="preserve">{escape(text)}</w:t></w:r></w:p>'


def table(rows: Sequence[Sequence[str]]) -> str:
    cells = "".join("<w:tr>" + "".join(f"<w:tc>{paragraph(cell)}</w:tc>" for cell in row) + "</w:tr>" for row in rows)
    return f"<w:tbl><w:tblPr/>{cells}</w:tbl>"


def page_break() -> str:
    return '<w:p><w:r><w:br w:type="page"/></w:r></w:p>'


def new_page_paragraph(text: str, value: str = "1") -> str:
    starts = f'<w:pPr><w:pageBreakBefore w:val="{value}"/></w:pPr>'
    return f"<w:p>{starts}<w:r><w:t>{escape(text)}</w:t></w:r></w:p>"


def section_end(text: str) -> str:
    return f"<w:p><w:pPr><w:sectPr/></w:pPr><w:r><w:t>{escape(text)}</w:t></w:r></w:p>"


def last_section(kind: str) -> str:
    return f'<w:sectPr><w:type w:val="{kind}"/></w:sectPr>'


def docx_of(*body: str) -> bytes:
    document = f'{XML_DECLARATION}<w:document xmlns:w="{W_NS}"><w:body>{"".join(body)}</w:body></w:document>'
    parts = {"[Content_Types].xml": content_types(), "_rels/.rels": PACKAGE_RELS, "word/document.xml": document}
    return zip_bytes({name: text.encode() for name, text in parts.items()})


def document_xml(blocks: Sequence[Block]) -> str:
    body = "".join(paragraph(block) if isinstance(block, str) else table(block) for block in blocks)
    return f'{XML_DECLARATION}<w:document xmlns:w="{W_NS}"><w:body>{body}</w:body></w:document>'


def edge_xml(kind: str, text: str) -> str:
    root = "hdr" if kind == "header" else "ftr"
    return f'{XML_DECLARATION}<w:{root} xmlns:w="{W_NS}">{paragraph(text)}</w:{root}>'


def content_types(main_type: str = DOCX_MAIN_TYPE) -> str:
    return (
        f"{XML_DECLARATION}"
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        f'<Override PartName="/word/document.xml" ContentType="{main_type}"/>'
        "</Types>"
    )


PACKAGE_RELS = (
    f"{XML_DECLARATION}"
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"'
    ' Target="word/document.xml"/></Relationships>'
)


def docx_bytes(
    blocks: Sequence[Block],
    *,
    main_type: str = DOCX_MAIN_TYPE,
    edges: Mapping[str, str] | None = None,
    extra: Mapping[str, bytes] | None = None,
) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", content_types(main_type))
        archive.writestr("_rels/.rels", PACKAGE_RELS)
        archive.writestr("word/document.xml", document_xml(blocks))
        for name, text in (edges or {}).items():
            archive.writestr(f"word/{name}.xml", edge_xml("header" if name.startswith("header") else "footer", text))
        for name, data in (extra or {}).items():
            archive.writestr(name, data)
    return buffer.getvalue()


def zip_bytes(parts: Mapping[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in parts.items():
            archive.writestr(name, data)
    return buffer.getvalue()


VISIT_DOCX_BLOCKS: tuple[Block, ...] = (
    "Patient: REYES, MARISOL DOB: 03/14/1959",
    "Date of service: 11/24/2026 Place of service: 11",
    "Rendering provider: Elena Varga MD NPI 1234567893",
    (("Vital", "Value"), ("Blood pressure", "128/82"), ("Pulse", "72")),
    "Assessment: hypertension, stable. Continue lisinopril 10 mg daily.",
)
