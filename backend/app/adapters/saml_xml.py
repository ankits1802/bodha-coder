from __future__ import annotations

from lxml import etree

__all__ = [
    "DS",
    "MAX_XML_BYTES",
    "MD",
    "SAML",
    "SAMLP",
    "ids_in",
    "text_of",
]

SAMLP = "urn:oasis:names:tc:SAML:2.0:protocol"
SAML = "urn:oasis:names:tc:SAML:2.0:assertion"
MD = "urn:oasis:names:tc:SAML:2.0:metadata"
DS = "http://www.w3.org/2000/09/xmldsig#"
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"
ID_ATTRIBUTES = ("ID", "Id", "id", XML_ID)
MAX_XML_BYTES = 1_000_000


def text_of(element: etree._Element | None) -> str:
    if element is None or len(element) > 0:
        return ""
    return (element.text or "").strip()


def ids_in(root: etree._Element) -> list[str]:
    elements = root.iter(etree.Element)
    return [value for element in elements for name in ID_ATTRIBUTES if (value := element.get(name)) is not None]
