from __future__ import annotations

import asyncio
import logging
from collections.abc import Iterator, Mapping, Sequence
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.adapters.ocr import OcrRefused, OcrUnavailable, OcrWord, PageLines, check_page_pdf

__all__ = ["REFUSED_CODES", "TEXTRACT", "TextractPageReader", "page_lines"]

logger = logging.getLogger("bodha.ocr")
TEXTRACT = "textract"
REFUSED_CODES = frozenset(
    {"BadDocumentException", "DocumentTooLargeException", "UnsupportedDocumentException", "InvalidParameterException"}
)
UNREADABLE_ANSWER = "page reading answered in a form Bodha cannot read"
Block = Mapping[str, Any]


class TextractPageReader:
    def __init__(self, region: str, *, client: Any = None) -> None:
        self._client: Any = client or boto3.client(
            "textract", region_name=region, config=Config(retries={"max_attempts": 5, "mode": "standard"})
        )

    @property
    def name(self) -> str:
        return TEXTRACT

    async def read_page(self, page_pdf: bytes) -> PageLines:
        await asyncio.to_thread(check_page_pdf, page_pdf)
        answer = await asyncio.to_thread(self._detect, page_pdf)
        return page_lines(answer.get("Blocks") or [])

    def _detect(self, page_pdf: bytes) -> Block:
        try:
            return self._client.detect_document_text(Document={"Bytes": page_pdf})
        except ClientError as error:
            code = str(error.response.get("Error", {}).get("Code") or "error")
            logger.warning("Textract did not read a page (%s)", code)
            if code in REFUSED_CODES:
                raise OcrRefused(f"the page could not be read ({code})") from error
            raise OcrUnavailable(f"page reading is unavailable ({code})") from error
        except BotoCoreError as error:
            logger.warning("Textract did not read a page (%s)", type(error).__name__)
            raise OcrUnavailable("page reading is unavailable") from error


def page_lines(blocks: Sequence[Block]) -> PageLines:
    words = {block.get("Id"): block for block in blocks if block.get("BlockType") == "WORD"}
    try:
        lines = [tuple(_word(words[child]) for child in _children(block, words)) for block in _lines(blocks)]
    except (KeyError, TypeError, ValueError) as error:
        raise OcrUnavailable(UNREADABLE_ANSWER) from error
    return tuple(line for line in lines if line)


def _lines(blocks: Sequence[Block]) -> Iterator[Block]:
    return (block for block in blocks if block.get("BlockType") == "LINE")


def _children(line: Block, words: Mapping[Any, Block]) -> list[str]:
    linked = [child for link in line.get("Relationships") or [] if link["Type"] == "CHILD" for child in link["Ids"]]
    return [child for child in linked if child in words and str(words[child].get("Text") or "").strip()]


def _word(block: Block) -> OcrWord:
    box = block["Geometry"]["BoundingBox"]
    return OcrWord(
        text=str(block["Text"]).strip(),
        left=_fraction(box["Left"]),
        top=_fraction(box["Top"]),
        width=_fraction(box["Width"]),
        height=_fraction(box["Height"]),
    )


def _fraction(value: Any) -> float:
    return min(1.0, max(0.0, float(value)))
