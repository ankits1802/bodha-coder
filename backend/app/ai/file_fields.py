from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError
from pydantic.json_schema import SkipJsonSchema

from app.ai.contracts import ModelRequest
from app.ai.json_text import parse_json_loose
from app.ai.prompts.file_fields import FILE_FIELDS_SYSTEM, FILE_FIELDS_TASK, FILE_HEADING
from app.ai.schema import gemini_schema, without_bounds
from app.core.quotes import NoteQuotes, folded_words

__all__ = [
    "FILE_FIELDS_VERSION",
    "FILE_TEXT_LIMIT",
    "IN_NAME",
    "NOT_FOUND",
    "ON_PAGE",
    "ONE_NOTE",
    "SEVERAL_NOTES",
    "UNSURE_NOTES",
    "CodeAnswer",
    "DateAnswer",
    "FieldLists",
    "FileFieldsAnswer",
    "FileText",
    "Found",
    "ListedPayer",
    "ListedPlace",
    "ListedProvider",
    "PatientAnswer",
    "PayerAnswer",
    "PlaceAnswer",
    "ProviderAnswer",
    "Quoted",
    "capped_pages",
    "file_fields_request",
    "file_fields_schema",
    "located",
    "read_file_fields",
    "request_key",
    "requested_file",
]

FILE_FIELDS_VERSION = "2026.12.22"
NotesHeld = Literal["", "one", "several", "unsure"]
ONE_NOTE: NotesHeld = "one"
SEVERAL_NOTES: NotesHeld = "several"
UNSURE_NOTES: NotesHeld = "unsure"
FILE_TEXT_LIMIT = 30_000
LAST_PAGE_SHARE = 4
Found = Literal["", "page", "name"]
NOT_FOUND: Found = ""
ON_PAGE: Found = "page"
IN_NAME: Found = "name"

logger = logging.getLogger(__name__)


class Quoted(BaseModel):
    quote: str = ""
    found: SkipJsonSchema[Found] = NOT_FOUND

    @property
    def quoted(self) -> bool:
        return self.found != NOT_FOUND


class ProviderAnswer(Quoted):
    id: str = ""
    name: str = ""
    npi: str = ""


class DateAnswer(Quoted):
    date: str = ""
    disagrees: bool = False


class PlaceAnswer(Quoted):
    code: str = ""


class PatientAnswer(Quoted):
    name: str = ""
    birthDate: str = ""


class CodeAnswer(Quoted):
    code: str = ""
    modifiers: list[str] = Field(default_factory=list)
    named: SkipJsonSchema[bool] = False


class PayerAnswer(Quoted):
    id: str = ""


class FileFieldsAnswer(BaseModel):
    notes: NotesHeld = ""
    provider: ProviderAnswer = Field(default_factory=ProviderAnswer)
    serviceDate: DateAnswer = Field(default_factory=DateAnswer)
    place: PlaceAnswer = Field(default_factory=PlaceAnswer)
    patient: PatientAnswer = Field(default_factory=PatientAnswer)
    billedCodes: list[CodeAnswer] = Field(default_factory=list)
    payer: PayerAnswer = Field(default_factory=PayerAnswer)
    transcribed: SkipJsonSchema[bool] = False


@dataclass(frozen=True)
class ListedProvider:
    id: str
    name: str
    npi: str | None


@dataclass(frozen=True)
class ListedPlace:
    code: str
    name: str


@dataclass(frozen=True)
class ListedPayer:
    id: str
    name: str
    plan_type: str


@dataclass(frozen=True)
class FieldLists:
    providers: tuple[ListedProvider, ...] = ()
    places: tuple[ListedPlace, ...] = ()
    payers: tuple[ListedPayer, ...] = ()


@dataclass(frozen=True)
class FileText:
    name: str
    pages: tuple[str, ...]
    transcribed: bool = False


def file_fields_schema() -> dict[str, Any]:
    return without_bounds(gemini_schema(FileFieldsAnswer))


def file_fields_request(file: FileText, lists: FieldLists) -> ModelRequest:
    payload = {
        "fileName": file.name,
        "pages": capped_pages(file.pages),
        "providers": [{"id": item.id, "name": item.name, "npi": item.npi or ""} for item in lists.providers],
        "places": [{"code": item.code, "name": item.name} for item in lists.places],
        "payers": [{"id": item.id, "name": item.name, "planType": item.plan_type} for item in lists.payers],
    }
    body = json.dumps(payload, ensure_ascii=False, indent=1)
    return ModelRequest(f"{FILE_FIELDS_TASK}\n{FILE_HEADING}\n{body}\n", file_fields_schema(), FILE_FIELDS_SYSTEM)


def request_key(request: ModelRequest, model: str) -> str:
    digest = hashlib.sha256()
    for part in (FILE_FIELDS_VERSION, model, request.system or "", request.prompt):
        digest.update(part.encode())
        digest.update(b"\0")
    return digest.hexdigest()


def requested_file(prompt: str) -> dict[str, Any]:
    heading = prompt.find(f"\n{FILE_HEADING}\n")
    start = prompt.find("{", heading) if heading >= 0 else -1
    if start < 0:
        raise ValueError("the prompt holds no file")
    found, _ = json.JSONDecoder().raw_decode(prompt, start)
    if not isinstance(found, dict):
        raise ValueError("the prompt's file is not an object")
    return found


def capped_pages(pages: Sequence[str], limit: int = FILE_TEXT_LIMIT) -> list[str]:
    if sum(len(page) for page in pages) <= limit:
        return list(pages)
    if len(pages) == 1:
        return [pages[0][:limit]]
    last = pages[-1][: limit // LAST_PAGE_SHARE]
    kept: list[str] = []
    room = limit - len(last)
    for page in pages[:-1]:
        if room <= 0:
            break
        kept.append(page[:room])
        room -= len(kept[-1])
    return [*kept, last]


def read_file_fields(text: str, file: FileText) -> FileFieldsAnswer | None:
    try:
        answer = FileFieldsAnswer.model_validate(parse_json_loose(text))
    except (ValueError, ValidationError):
        logger.warning("the file fields answer is not valid JSON of the schema (%d characters)", len(text))
        return None
    return located(answer, file)


def located(answer: FileFieldsAnswer, file: FileText) -> FileFieldsAnswer:
    pages, name, named = NoteQuotes("\n".join(file.pages)), NoteQuotes(file.name), folded_words(file.name)

    def placed[Item: Quoted](item: Item) -> Item:
        return item.model_copy(update={"found": _where(item.quote, pages, name)})

    return answer.model_copy(
        update={
            "provider": placed(answer.provider),
            "serviceDate": placed(answer.serviceDate),
            "place": placed(answer.place),
            "patient": placed(answer.patient),
            "billedCodes": [
                placed(code).model_copy(update={"named": code.code.strip().casefold() in named})
                for code in answer.billedCodes
            ],
            "payer": placed(answer.payer),
            "transcribed": file.transcribed,
        }
    )


def _where(quote: str, pages: NoteQuotes, name: NoteQuotes) -> Found:
    if not quote.strip():
        return NOT_FOUND
    if pages.contains(quote):
        return ON_PAGE
    return IN_NAME if name.contains(quote) else NOT_FOUND
