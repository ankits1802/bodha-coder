from __future__ import annotations

import asyncio

from app.adapters.ocr import PageLines, check_page_pdf

__all__ = ["FAKE_OCR", "FakePageReader"]

FAKE_OCR = "fake"


class FakePageReader:
    def __init__(self, lines: PageLines = ()) -> None:
        self._lines = lines
        self.pages: list[bytes] = []

    @property
    def name(self) -> str:
        return FAKE_OCR

    async def read_page(self, page_pdf: bytes) -> PageLines:
        await asyncio.to_thread(check_page_pdf, page_pdf)
        self.pages.append(page_pdf)
        return self._lines
