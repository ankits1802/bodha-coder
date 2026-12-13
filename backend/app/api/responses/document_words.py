from typing import Literal

from app.api.responses.base import View
from app.services.page_words import WORDS_STATES

__all__ = ["DocumentWords", "ScanPage", "ScanWord"]


class ScanWord(View):
    text: str
    left: float
    top: float
    width: float
    height: float


class ScanPage(View):
    page: int
    lines: list[list[ScanWord]]


class DocumentWords(View):
    state: Literal[WORDS_STATES]
    pages: list[ScanPage]
    unread: int
    unread_pages: list[int]
