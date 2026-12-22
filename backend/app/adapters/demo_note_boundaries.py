from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from app.ai.prompts.note_boundaries import PAGES_HEADING

__all__ = ["BOUNDARY_PARTS", "demo_boundaries", "demo_notes_held", "requested_pages"]

BOUNDARY_PARTS = ("pages",)
PATIENT_LABEL = "Patient:"
DATE_LABEL = "Date of service:"
COVER_WORDS = "Fax cover sheet"
TYPED_DATE = "%m/%d/%Y"
MAX_QUOTE = 120
NEXT_LABELS = ("DOB:", DATE_LABEL, "Place of service:", "Sex:", "Provider:", "NPI:", "MRN:", "Insurance:")


def requested_pages(prompt: str) -> list[dict[str, Any]]:
    heading = prompt.find(f"\n{PAGES_HEADING}\n")
    start = prompt.find("{", heading) if heading >= 0 else -1
    if start < 0:
        raise ValueError("the prompt holds no pages")
    found, _ = json.JSONDecoder().raw_decode(prompt, start)
    return list(found["pages"])


def demo_boundaries(prompt: str) -> dict[str, Any]:
    note, last, answers = 0, ("", ""), []
    for page in requested_pages(prompt):
        text = str(page["text"])
        stated = _stated(text)
        if _starts_another(stated, last):
            note, last = note + 1, stated
        cover = COVER_WORDS in text
        answers.append(_answer(int(page["page"]), 0 if cover else max(note, 1), "cover" if cover else "note", stated))
    return {"pages": answers}


def demo_notes_held(pages: Sequence[str]) -> str:
    found, last = 0, ("", "")
    for page in pages:
        stated = _stated(page)
        if _starts_another(stated, last):
            found, last = found + 1, stated
    return "several" if found > 1 else "one"


def _starts_another(stated: tuple[str, str], last: tuple[str, str]) -> bool:
    return bool(stated[0]) and stated != last


def _stated(text: str) -> tuple[str, str]:
    words = " ".join(text.split())
    _, named, rest = words.partition(PATIENT_LABEL)
    if not named:
        return "", ""
    end = min((rest.find(label) for label in NEXT_LABELS if label in rest), default=len(rest))
    _, dated, day = words.partition(DATE_LABEL)
    return rest[:end].strip()[:MAX_QUOTE], day.split()[0].strip(".,;") if dated and day.split() else ""


def _answer(page: int, note: int, kind: str, stated: tuple[str, str]) -> dict[str, Any]:
    patient, day = stated
    return {
        "page": page,
        "kind": kind,
        "note": note,
        "secondNote": False,
        "patient": {"value": patient, "quote": patient},
        "serviceDate": {"value": _iso(day), "quote": day if _iso(day) else ""},
    }


def _iso(day: str) -> str:
    try:
        return datetime.strptime(day, TYPED_DATE).date().isoformat()
    except ValueError:
        return ""
