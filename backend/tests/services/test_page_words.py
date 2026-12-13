from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.adapters.ocr import OcrWord
from app.services.page_words import stored_words, words_file
from tests.scans import SCAN_LINES, SCAN_LINES_JSON


class ReleasedWordsPage(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    page: int = Field(ge=1)
    lines: list[list[OcrWord]]


class ReleasedWordsFile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: Literal[1]
    pages: list[ReleasedWordsPage]


def test_a_run_that_skipped_no_page_writes_the_words_file_a_release_before_skipped_pages_reads():
    data = words_file({1: SCAN_LINES, 3: SCAN_LINES}, [])

    released = ReleasedWordsFile.model_validate_json(data)

    assert [page.page for page in released.pages] == [1, 3]
    assert json.loads(data) == {
        "version": 1,
        "pages": [{"page": 1, "lines": SCAN_LINES_JSON}, {"page": 3, "lines": SCAN_LINES_JSON}],
    }
    assert stored_words(data).skipped == []


def test_a_run_that_skipped_pages_names_them_in_a_version_two_file():
    data = words_file({1: SCAN_LINES}, [23, 21, 22])

    assert json.loads(data)["version"] == 2
    assert stored_words(data).skipped == [21, 22, 23]
