from __future__ import annotations

import json
from datetime import date, datetime
from typing import Any

from app.adapters.demo_model import DEMO_MODEL, demo_tokens
from app.ai.contracts import ModelReply
from app.ai.errors import ModelRequestRejected
from app.ai.file_fields import requested_file

__all__ = ["DemoFileReader", "demo_file_fields"]

DATE_LABEL = "Date of service:"
PLACE_LABEL = "Place of service:"
PATIENT_LABEL = "Patient:"
BIRTH_LABEL = "DOB:"
NEXT_LABELS = (BIRTH_LABEL, DATE_LABEL, PLACE_LABEL, "Sex:", "Provider:", "NPI:", "MRN:", "Insurance:")
CODE_LABEL = "CPT coded"
NAME_PARTS = " - "
TYPED_DATE = "%m/%d/%Y"
CODE_LENGTH = 5
CODE_WORDS = 3
EDGES = ":,.;"
NAME_MARKS = " ',.-"
MIN_NAME_PARTS = 3
DOCUMENT_WORDS = frozenset({"visit", "note", "progress", "consult", "encounter", "office", "follow-up"})


class DemoFileReader:
    async def generate(
        self, prompt: str, *, schema: dict[str, Any] | None, pdf: bytes | None = None, system: str | None = None
    ) -> ModelReply:
        try:
            file = requested_file(prompt)
        except ValueError as error:
            raise ModelRequestRejected("The demo model found no file in the prompt.") from error
        answer = json.dumps(demo_file_fields(file))
        return ModelReply(
            text=answer, model=DEMO_MODEL, input_tokens=demo_tokens(prompt), output_tokens=demo_tokens(answer)
        )

    async def aclose(self) -> None:
        return None


def demo_file_fields(file: dict[str, Any]) -> dict[str, Any]:
    text, name = " ".join(" ".join(file.get("pages", [])).split()), str(file.get("fileName", ""))
    return {
        "provider": _provider(text, file.get("providers", [])),
        "serviceDate": _service_date(text, name),
        "place": _place(text, file.get("places", [])),
        "patient": _patient(text) or _named_patient(name, file.get("providers", [])),
        "billedCodes": [*_stated_codes(text), *_named_codes(name)],
        "payer": _payer(text, file.get("payers", [])),
    }


def _provider(text: str, providers: list[dict[str, str]]) -> dict[str, str]:
    for item in providers:
        if item.get("npi") and item["npi"] in text:
            return {"id": item["id"], "name": item["name"], "npi": item["npi"], "quote": item["npi"]}
    for item in providers:
        if item.get("name") and item["name"] in text:
            return {"id": item["id"], "name": item["name"], "quote": item["name"]}
    return {}


def _service_date(text: str, name: str) -> dict[str, Any]:
    typed = _word_after(text, DATE_LABEL)
    day = _typed_day(typed)
    first = name.split(NAME_PARTS)[0].strip()
    named = _iso_day(first)
    if day is not None:
        disagrees = named is not None and named != day
        return {"date": day.isoformat(), "disagrees": disagrees, "quote": f"{DATE_LABEL} {typed}"}
    return {"date": named.isoformat(), "quote": first} if named is not None else {}


def _place(text: str, places: list[dict[str, str]]) -> dict[str, str]:
    code = _word_after(text, PLACE_LABEL)
    known = {item["code"] for item in places}
    return {"code": code, "quote": f"{PLACE_LABEL} {code}"} if code in known else {}


def _patient(text: str) -> dict[str, str]:
    _, found, rest = text.partition(PATIENT_LABEL)
    rest = rest[: min((rest.find(label) for label in NEXT_LABELS if label in rest), default=len(rest))]
    words: list[str] = []
    for word in rest.split():
        if word.endswith(":"):
            break
        words.append(word)
    if not found or not words:
        return {}
    birth = _typed_day(_word_after(text, BIRTH_LABEL))
    named = " ".join(words)
    return {"name": named, "birthDate": birth.isoformat() if birth else "", "quote": f"{PATIENT_LABEL} {named}"}


def _named_patient(name: str, providers: list[dict[str, str]]) -> dict[str, str]:
    parts = [part.strip() for part in name.split(NAME_PARTS)]
    if len(parts) < MIN_NAME_PARTS or _iso_day(parts[0]) is None or not _is_code(parts[2].split(".")[0]):
        return {}
    named = parts[1]
    clinicians = {frozenset(item.get("name", "").casefold().split()) for item in providers}
    words = frozenset(named.casefold().split())
    if not all(char.isalpha() or char in NAME_MARKS for char in named) or words in clinicians or words & DOCUMENT_WORDS:
        return {}
    return {"name": named, "quote": named}


def _stated_codes(text: str) -> list[dict[str, Any]]:
    _, found, rest = text.partition(CODE_LABEL)
    for word in rest.split()[:CODE_WORDS] if found else ():
        code, _, modifier = word.strip(EDGES).partition("-")
        if _is_code(code):
            quote = f"{CODE_LABEL}{rest[: rest.index(word) + len(word)]}"
            return [{"code": code, "modifiers": [modifier] if modifier else [], "quote": quote.strip(EDGES)}]
    return []


def _named_codes(name: str) -> list[dict[str, Any]]:
    parts = (part.strip().split(".")[0] for part in name.split(NAME_PARTS))
    return [{"code": part, "modifiers": [], "quote": part} for part in parts if _is_code(part)]


def _payer(text: str, payers: list[dict[str, str]]) -> dict[str, str]:
    named = next((item for item in payers if item.get("name") and item["name"] in text), None)
    return {"id": named["id"], "quote": named["name"]} if named is not None else {}


def _is_code(text: str) -> bool:
    return len(text) == CODE_LENGTH and text.isdigit()


def _word_after(text: str, label: str) -> str:
    _, found, rest = text.partition(label)
    words = rest.split()
    return words[0].strip(EDGES) if found and words else ""


def _typed_day(text: str) -> date | None:
    try:
        return datetime.strptime(text, TYPED_DATE).date()
    except ValueError:
        return None


def _iso_day(text: str) -> date | None:
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None
