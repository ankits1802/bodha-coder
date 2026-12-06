from __future__ import annotations

from app.adapters.fake_ocr import FAKE_OCR, FakePageReader
from app.adapters.ocr import PageReader
from app.adapters.textract_ocr import TextractPageReader
from app.core.config import Settings

__all__ = ["build_page_reader"]


def build_page_reader(settings: Settings) -> PageReader:
    if settings.ocr_backend == FAKE_OCR:
        return FakePageReader()
    return TextractPageReader(settings.s3_region)
