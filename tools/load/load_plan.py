from __future__ import annotations

import io
import json
import textwrap
from dataclasses import dataclass
from datetime import date, timedelta

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen.canvas import Canvas

__all__ = [
    "BILLED_CODES",
    "FILES_PER_REQUEST",
    "MARKER",
    "PLACE_CODE",
    "VISIT_TYPE",
    "UploadChunk",
    "Visit",
    "chunks",
    "detail_of",
    "details_json",
    "file_name",
    "note_pdf",
    "note_text",
    "patient_of",
    "service_days",
    "visit_plan",
]

MARKER = "LOADTEST SYNTHETIC"
FILES_PER_REQUEST = 25
PLACE_CODE = "11"
VISIT_TYPE = "Established patient"
BILLED_CODES = ("99213", "99214", "99213, I10", "99214, E11.9", "99212", "99215, I10")
CONSONANTS = "bdfgklmnprstvz"
VOWELS = "aeiou"
FIRST_NAMES = 60
LAST_SYLLABLES = 4
OLDEST_BIRTH = date(1931, 1, 1)
BIRTH_SPAN_DAYS = 20_000
LINE_WIDTH = 90
FIRST_LINE = 740
LINE_STEP = 14
TEMPLATE = (
    "Chief complaint: follow-up of chronic conditions. Review of systems negative except as noted in the history. "
    "Vital signs reviewed and stable. Medications reconciled with the facility record."
)


@dataclass(frozen=True)
class Visit:
    number: int
    service_date: date
    first: str
    last: str
    birth_date: date
    billed: str

    @property
    def patient(self) -> str:
        return f"{self.first} {self.last}"


@dataclass(frozen=True)
class UploadChunk:
    number: int
    visits: tuple[Visit, ...]


def service_days(today: date, months: int) -> list[date]:
    if months < 1:
        raise ValueError(f"spread the notes over at least one month, not {months}")
    first_of_month = today.replace(day=1)
    start = first_of_month
    for _ in range(months):
        start = (start - timedelta(days=1)).replace(day=1)
    return [start + timedelta(days=offset) for offset in range((first_of_month - start).days)]


def visit_plan(count: int, days: list[date]) -> list[Visit]:
    if count < 1 or not days:
        raise ValueError(f"plan at least one note on at least one day, not {count} on {len(days)}")
    return [_visit(number, days[number * len(days) // count]) for number in range(count)]


def chunks(visits: list[Visit], size: int = FILES_PER_REQUEST) -> list[UploadChunk]:
    ordered = sorted(visits, key=lambda visit: (visit.service_date, visit.number))
    return [
        UploadChunk(index, tuple(ordered[start : start + size]))
        for index, start in enumerate(range(0, len(ordered), size))
    ]


def patient_of(number: int) -> tuple[str, str]:
    first = _word(number % FIRST_NAMES + FIRST_NAMES, 2)
    last = _word(number, LAST_SYLLABLES)
    return first.title(), last.title()


def file_name(visit: Visit) -> str:
    code = visit.billed.split(",")[0]
    return f"{visit.service_date.isoformat()} - {visit.last.upper()} {visit.first.upper()} - {code} - {MARKER}.pdf"


def note_text(visit: Visit, provider_name: str) -> str:
    return (
        f"{MARKER} note {visit.number}. Patient: {visit.patient}   DOB: {visit.birth_date:%m/%d/%Y}   "
        f"Date of service: {visit.service_date:%m/%d/%Y}   Place of service: {PLACE_CODE}   "
        f"Provider: {provider_name}, MD. {TEMPLATE} "
        f"Synthetic follow-up visit {visit.number}, no patient data. Blood pressure {110 + visit.number % 40}/"
        f"{70 + visit.number % 20}. Assessment and plan: hypertension, continue current medication. "
        f"Return in {1 + visit.number % 12} weeks. Electronically signed: {provider_name}, MD"
    )


def note_pdf(text: str) -> bytes:
    buffer = io.BytesIO()
    canvas = Canvas(buffer, pagesize=letter, invariant=1)
    for index, line in enumerate(textwrap.wrap(text, LINE_WIDTH)):
        canvas.drawString(40, FIRST_LINE - index * LINE_STEP, line)
    canvas.showPage()
    canvas.save()
    return buffer.getvalue()


def detail_of(visit: Visit, provider_id: str) -> dict[str, str | bool | None]:
    return {
        "billed": visit.billed,
        "visit_type": None,
        "provider_id": provider_id,
        "service_date": visit.service_date.isoformat(),
        "place_code": PLACE_CODE,
        "upload_anyway": False,
    }


def details_json(chunk: UploadChunk, provider_id: str) -> str:
    return json.dumps([detail_of(visit, provider_id) for visit in chunk.visits])


def _visit(number: int, day: date) -> Visit:
    first, last = patient_of(number)
    birth = OLDEST_BIRTH + timedelta(days=number * 7919 % BIRTH_SPAN_DAYS)
    return Visit(number, day, first, last, birth, BILLED_CODES[number % len(BILLED_CODES)])


def _word(number: int, syllables: int) -> str:
    letters = []
    for _ in range(syllables):
        number, consonant = divmod(number, len(CONSONANTS))
        number, vowel = divmod(number, len(VOWELS))
        letters.append(CONSONANTS[consonant] + VOWELS[vowel])
    return "".join(letters)
