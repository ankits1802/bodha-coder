from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from app.core.quotes import NoteQuotes, folded_text
from app.models.passages import ASSESSMENT_PLAN, EXAM, HPI, PASSAGE_SECTIONS, ROS, SECTIONS, TIME

__all__ = [
    "ASSESSMENT_PLAN",
    "EXAM",
    "HPI",
    "MIN_PASSAGE_WORDS",
    "PASSAGE_SECTIONS",
    "PLACEHOLDER",
    "ROS",
    "SECTIONS",
    "TIME",
    "Passage",
    "StatedTime",
    "TextSpan",
    "name_words",
    "normal_words",
    "note_paragraphs",
    "note_passages",
    "states_minutes",
    "time_statements",
]

MIN_PASSAGE_WORDS = 20
MIN_NAME_LETTERS = 2
PLACEHOLDER = "#"
SECTION_HEADINGS = {
    HPI: ("history of present illness", "history of the present illness", "interval history", "hpi", "subjective"),
    ROS: ("review of systems", "ros"),
    EXAM: ("physical examination", "physical exam", "examination", "exam", "objective", "pe"),
    ASSESSMENT_PLAN: (
        "assessment and plan",
        "assessment & plan",
        "assessment/plan",
        "impression and plan",
        "impression/plan",
        "a/p",
        "a&p",
        "assessment",
        "impression",
        "plan",
    ),
}
SKIPPED_HEADINGS = (
    "chief complaint",
    "cc",
    "reason for visit",
    "past medical history",
    "pmh",
    "past surgical history",
    "psh",
    "social history",
    "family history",
    "medications",
    "current medications",
    "medication list",
    "meds",
    "allergies",
    "vital signs",
    "vitals",
    "labs",
    "lab results",
    "laboratory",
    "results",
    "imaging",
    "orders",
    "diagnoses",
    "diagnosis",
    "problem list",
    "code status",
    "immunizations",
    "patient",
    "patient name",
    "name",
    "dob",
    "date of birth",
    "mrn",
    "date of service",
    "dos",
    "provider",
    "facility",
    "location",
    "room",
)
SIGNATURE_MARKERS = (
    "electronically signed",
    "signed by",
    "signature",
    "attestation",
    "i attest",
    "attested",
    "cosigned",
    "dictated by",
)
SECTION_OF = {heading: section for section, names in SECTION_HEADINGS.items() for heading in names}
HEADINGS = sorted([*SECTION_OF, *SKIPPED_HEADINGS], key=len, reverse=True)
LABELS = "|".join(re.escape(name) for name in HEADINGS)
HEADING = re.compile(
    rf"^[ \t]*(?P<label>{LABELS})(?:[ \t]*/[ \t]*(?P<also>{LABELS}))?(?:[ \t]*\([^()\n]{{1,60}}\))?"
    r"[ \t]*(?:[:\-\u2013\u2014][ \t]*|$)",
    re.IGNORECASE,
)
SIGNATURE = re.compile(r"^[ \t]*(?:" + "|".join(re.escape(name) for name in SIGNATURE_MARKERS) + r")\b", re.IGNORECASE)
ITEM = re.compile(r"^[ \t]*(?:\d{1,2}[.)]|#\d{1,2}|[-\u2022*])[ \t]+")
SENTENCE = re.compile(r".+?(?:[.!?](?=\s|$)|$)", re.DOTALL)
STATED_MINUTES = re.compile(r"\b(\d{1,4}) ?(?:minutes?|mins?)\b")
LETTERS = re.compile(r"[^\W\d_]+")
WORD_PARTS = re.compile(r"[^\W_]+")
DIGIT = re.compile(r"\d")
MONTHS = frozenset(
    {
        "january",
        "february",
        "march",
        "april",
        "may",
        "june",
        "july",
        "august",
        "september",
        "october",
        "november",
        "december",
        "jan",
        "feb",
        "mar",
        "apr",
        "jun",
        "jul",
        "aug",
        "sep",
        "sept",
        "oct",
        "nov",
        "dec",
    }
)


@dataclass(frozen=True)
class TextSpan:
    section: str | None
    start: int
    end: int


@dataclass(frozen=True)
class Passage:
    section: str
    start: int
    end: int
    words: tuple[str, ...]


@dataclass(frozen=True)
class StatedTime:
    quote: str
    minutes: int


def note_passages(text: str, drop: frozenset[str] = frozenset()) -> list[Passage]:
    found = []
    for span in note_paragraphs(text):
        if span.section not in PASSAGE_SECTIONS:
            continue
        words = normal_words(text[span.start : span.end], drop)
        if len(words) >= MIN_PASSAGE_WORDS:
            found.append(Passage(span.section, span.start, span.end, words))
    return found


def states_minutes(text: str, minutes: int) -> bool:
    return str(minutes) in STATED_MINUTES.findall(folded_text(text))


def time_statements(text: str, stated: StatedTime | None, drop: frozenset[str] = frozenset()) -> list[Passage]:
    if stated is None or not _checked(stated, text):
        return []
    pieces = _minute_pieces(stated)
    found = []
    for span in note_paragraphs(text):
        for start, end in _sentences(text, span):
            sentence = text[start:end]
            if _holds_statement(sentence, stated.minutes, pieces):
                found.append(Passage(TIME, start, end, normal_words(sentence, drop, keep_numbers=True)))
    return found


def note_paragraphs(text: str) -> list[TextSpan]:
    builder = _Paragraphs()
    for offset, line in _lines(text):
        builder.take(offset, line)
    builder.close()
    return builder.spans


def normal_words(text: str, drop: frozenset[str] = frozenset(), *, keep_numbers: bool = False) -> tuple[str, ...]:
    folded = text.casefold()
    if keep_numbers:
        return tuple(word for word in WORD_PARTS.findall(folded) if word not in drop)
    words: list[str] = []
    for token in folded.split():
        if DIGIT.search(token):
            words.append(PLACEHOLDER)
        else:
            words.extend(word for word in LETTERS.findall(token) if word not in drop)
    return _dates_folded(words)


def name_words(name: str | None) -> frozenset[str]:
    found = LETTERS.findall(name.casefold()) if name else []
    return frozenset(word for word in found if len(word) >= MIN_NAME_LETTERS)


class _Paragraphs:
    def __init__(self) -> None:
        self.section: str | None = None
        self.start: int | None = None
        self.end = 0
        self.spans: list[TextSpan] = []

    def close(self) -> None:
        if self.start is not None:
            self.spans.append(TextSpan(self.section, self.start, self.end))
        self.start = None

    def take(self, offset: int, line: str) -> None:
        if not line.strip():
            self.close()
            return
        heading = HEADING.match(line)
        if heading is not None:
            self.close()
            self.section = _section_of(heading)
            self._extend(offset, line, heading.end())
            return
        if SIGNATURE.match(line) is not None:
            self.close()
            self.section = None
        elif ITEM.match(line) is not None:
            self.close()
        self._extend(offset, line, 0)

    def _extend(self, offset: int, line: str, column: int) -> None:
        rest = line[column:]
        if not rest.strip():
            return
        if self.start is None:
            self.start = offset + column + len(rest) - len(rest.lstrip())
        self.end = offset + len(line.rstrip())


def _section_of(heading: re.Match[str]) -> str | None:
    labels = (heading.group("label"), heading.group("also") or "")
    return next((SECTION_OF[label.casefold()] for label in labels if label.casefold() in SECTION_OF), None)


def _lines(text: str) -> Iterator[tuple[int, str]]:
    offset = 0
    for line in text.splitlines(keepends=True):
        yield offset, line.rstrip("\r\n")
        offset += len(line)


def _sentences(text: str, span: TextSpan) -> Iterator[tuple[int, int]]:
    for found in SENTENCE.finditer(text, span.start, span.end):
        sentence = found.group()
        start = found.start() + len(sentence) - len(sentence.lstrip())
        end = found.start() + len(sentence.rstrip())
        if end > start:
            yield start, end


def _checked(stated: StatedTime, text: str) -> bool:
    return states_minutes(stated.quote, stated.minutes) and NoteQuotes(text).contains(stated.quote)


def _minute_pieces(stated: StatedTime) -> tuple[str, ...]:
    pieces = (found.group() for found in SENTENCE.finditer(stated.quote))
    return tuple(f" {folded_text(piece)} " for piece in pieces if states_minutes(piece, stated.minutes))


def _holds_statement(sentence: str, minutes: int, pieces: tuple[str, ...]) -> bool:
    folded = f" {folded_text(sentence)} "
    return states_minutes(sentence, minutes) and any(piece in folded or folded in piece for piece in pieces)


def _dates_folded(words: Sequence[str]) -> tuple[str, ...]:
    folded: list[str] = []
    for index, word in enumerate(words):
        shown = PLACEHOLDER if word in MONTHS and _beside_number(words, index) else word
        if shown == PLACEHOLDER and folded and folded[-1] == PLACEHOLDER:
            continue
        folded.append(shown)
    return tuple(folded)


def _beside_number(words: Sequence[str], index: int) -> bool:
    return any(0 <= at < len(words) and words[at] == PLACEHOLDER for at in (index - 1, index + 1))
