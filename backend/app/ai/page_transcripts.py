from __future__ import annotations

import re
from collections.abc import Sequence

from app.ai.contracts import PdfLayer, ReviewInputs
from app.core.quotes import folded_text

__all__ = ["marked_pages", "page_marker", "page_markers", "scanned_pages", "with_transcribed_pages"]

_MARKED = re.compile(r"\[Page (\d+)\]")
_MARKER = re.compile(r"^[ \t]*\[Page (\d+)\][ \t]*$", re.MULTILINE)


def page_marker(number: int) -> str:
    return f"[Page {number}]"


def page_markers(numbers: Sequence[int]) -> str:
    return ", ".join(page_marker(number) for number in numbers)


def marked_pages(text: str) -> tuple[int, ...]:
    return tuple(sorted({int(number) for number in _MARKED.findall(text)}))


def scanned_pages(inputs: ReviewInputs) -> tuple[int, ...]:
    if inputs.pdf_layer is None or not inputs.pdf or not (inputs.note_text or "").strip():
        return ()
    return inputs.pdf_layer.scanned


def with_transcribed_pages(layer: PdfLayer, transcript: str) -> str:
    found = _by_page(transcript)
    if found is None:
        return "\n".join((layer.text, transcript.strip())).strip()
    pages = [_with_words(text, found.pop(number, "")) for number, text in enumerate(layer.pages, start=1)]
    return "\n".join([*pages, *found.values()]).strip()


def _by_page(transcript: str) -> dict[int, str] | None:
    pieces = _MARKER.split(transcript)
    if len(pieces) == 1:
        return None
    words = [_joined(pieces[0], pieces[2]), *pieces[4::2]]
    found: dict[int, str] = {}
    for number, text in zip((int(number) for number in pieces[1::2]), words, strict=True):
        found[number] = _joined(found.get(number, ""), text)
    return found


def _with_words(text: str, words: str) -> str:
    if not words:
        return text
    return words if folded_text(text) in folded_text(words) else _joined(text, words)


def _joined(*parts: str) -> str:
    return "\n".join(part.strip() for part in parts if part.strip())
