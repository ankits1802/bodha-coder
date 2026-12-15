from __future__ import annotations

from collections.abc import Sequence
from io import BytesIO

from PIL import Image
from pypdf import PdfReader, PdfWriter
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

from app.adapters.ocr import OcrWord, PageLines
from tests.fakes import text_pdf

SCAN_HEIGHT = 792
FIRST_SCAN_WIDTH = 600
BLOOD = OcrWord(text="Blood", left=0.1, top=0.2, width=0.08, height=0.02)
PRESSURE = OcrWord(text="pressure", left=0.19, top=0.2, width=0.12, height=0.02)
READING = OcrWord(text="150/90", left=0.1, top=0.23, width=0.09, height=0.02)
SCAN_LINES: PageLines = ((BLOOD, PRESSURE), (READING,))
SCAN_LINES_JSON = [
    [
        {"text": "Blood", "left": 0.1, "top": 0.2, "width": 0.08, "height": 0.02},
        {"text": "pressure", "left": 0.19, "top": 0.2, "width": 0.12, "height": 0.02},
    ],
    [{"text": "150/90", "left": 0.1, "top": 0.23, "width": 0.09, "height": 0.02}],
]


def scan_width(number: int) -> int:
    return FIRST_SCAN_WIDTH + number


def scanned_pdf(pages: Sequence[str | None]) -> bytes:
    writer = PdfWriter()
    for number, text in enumerate(pages, start=1):
        if text is None:
            writer.add_blank_page(width=scan_width(number), height=SCAN_HEIGHT)
        else:
            writer.add_page(PdfReader(BytesIO(text_pdf(text))).pages[0])
    written = BytesIO()
    writer.write(written)
    return written.getvalue()


def page_widths(page_pdfs: Sequence[bytes]) -> list[int]:
    widths = []
    for page in page_pdfs:
        reader = PdfReader(BytesIO(page))
        assert len(reader.pages) == 1
        widths.append(round(float(reader.pages[0].mediabox.width)))
    return widths


def ocr_lines(lines: Sequence[str]) -> PageLines:
    return tuple(
        tuple(OcrWord(text=word, left=0.1, top=0.1 + row * 0.03, width=0.05, height=0.02) for word in line.split())
        for row, line in enumerate(lines)
    )


def pictured_pdf(pages: Sequence[str | None]) -> bytes:
    written = BytesIO()
    canvas = Canvas(written, pagesize=LETTER)
    for text in pages:
        if text is None:
            canvas.drawImage(ImageReader(Image.new("L", (40, 40), 128)), 40, 400, width=200, height=200)
        for index, line in enumerate((text or "").splitlines()):
            canvas.drawString(40, 740 - index * 14, line)
        canvas.showPage()
    canvas.save()
    return written.getvalue()
