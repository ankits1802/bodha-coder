from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from app.ai.contracts import ProblemEvidence
from app.core.passages import HEADING
from app.core.quotes import folded_text

__all__ = ["LIST_HEADINGS", "with_assessment_lines"]

LIST_HEADINGS = frozenset(
    {
        "problem list",
        "past medical history",
        "pmh",
        "past surgical history",
        "psh",
        "family history",
        "social history",
        "medications",
        "current medications",
        "medication list",
        "meds",
    }
)
INLINE_ITEM = re.compile(r"(?:^|(?<=\s))(?:\d{1,2}[.)]|#\d{1,2})(?=\s)")
SENTENCE_END = re.compile(r"(?<=[.;!?])\s+")


@dataclass(frozen=True)
class NoteItem:
    sentences: tuple[str, ...]
    listed: bool

    @property
    def text(self) -> str:
        return " ".join(self.sentences)


def with_assessment_lines(problems: Sequence[ProblemEvidence], note_text: str) -> list[ProblemEvidence]:
    items = list(_note_items(note_text))
    needles = [folded_text(problem.assessment_quote) for problem in problems]
    return [_with_line(problem, needle, needles, items) for problem, needle in zip(problems, needles, strict=True)]


def _with_line(problem: ProblemEvidence, needle: str, needles: list[str], items: list[NoteItem]) -> ProblemEvidence:
    found = [item for item in items if f" {needle}" in f" {item.text} "] if needle else []
    item = next((item for item in found if not item.listed), found[0] if found else None)
    if item is None:
        return problem.model_copy(update={"assessment_line": problem.assessment_quote, "listed_only": False})
    line = _line_from(item, needle, [other for other in needles if other and other != needle])
    return problem.model_copy(update={"assessment_line": line, "listed_only": item.listed})


def _line_from(item: NoteItem, needle: str, others: list[str]) -> str:
    text = f" {item.text} "
    start = text.index(f" {needle}") + 1
    quoted = start + len(needle)
    end = _sentence_end(item, quoted)
    cuts = [found + 1 for other in others if quoted <= (found := text.find(f" {other}", quoted)) and found + 1 < end]
    return text[start : min([end, *cuts])].strip()


def _sentence_end(item: NoteItem, position: int) -> int:
    reached = 1
    for sentence in item.sentences:
        reached += len(sentence) + 1
        if reached - 1 >= position:
            return reached - 1
    return reached


def _note_items(note_text: str) -> Iterator[NoteItem]:
    listed = False
    for line in note_text.splitlines():
        heading = HEADING.match(line)
        if heading is not None:
            listed = heading.group("label").casefold() in LIST_HEADINGS
            line = line[heading.end() :]
        for part in INLINE_ITEM.split(line):
            sentences = tuple(folded for sentence in SENTENCE_END.split(part) if (folded := folded_text(sentence)))
            if sentences:
                yield NoteItem(sentences, listed)
