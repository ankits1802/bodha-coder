from __future__ import annotations

from lxml import etree

__all__ = ["UnsafeXml", "hardened_parser", "parse_xml", "tag"]

DECLARATIONS = (b"<!DOCTYPE", b"<!ENTITY")


class UnsafeXml(ValueError):
    pass


def tag(namespace: str, name: str) -> str:
    return f"{{{namespace}}}{name}"


def hardened_parser() -> etree.XMLParser:
    return etree.XMLParser(
        resolve_entities=False,
        no_network=True,
        load_dtd=False,
        dtd_validation=False,
        huge_tree=False,
    )


def parse_xml(data: bytes, *, max_bytes: int) -> etree._Element:
    if len(data) > max_bytes:
        raise UnsafeXml("the document is too large")
    upper = data.upper()
    if any(marker in upper for marker in DECLARATIONS):
        raise UnsafeXml("document type declarations are not accepted")
    try:
        root = etree.fromstring(data, parser=hardened_parser())
    except (etree.XMLSyntaxError, ValueError) as error:
        raise UnsafeXml("the document is not well-formed XML") from error
    docinfo = root.getroottree().docinfo
    if docinfo.internalDTD is not None or docinfo.externalDTD is not None or docinfo.doctype:
        raise UnsafeXml("document type declarations are not accepted")
    if next(root.iter(etree.Entity), None) is not None:
        raise UnsafeXml("entities are not accepted")
    return root
