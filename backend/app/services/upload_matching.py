from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from string import digits

from app.ai.file_fields import (
    IN_NAME,
    ON_PAGE,
    CodeAnswer,
    DateAnswer,
    FileFieldsAnswer,
    PatientAnswer,
    PlaceAnswer,
    ProviderAnswer,
)
from app.codes.billing_codes import Code
from app.codes.note_codes import WrittenCode, visit_code_of, visit_modifiers
from app.core.quotes import folded_words
from app.services.billed_code_checks import is_cms_code

__all__ = [
    "CHECK_BELOW",
    "LABELLED_PLACE",
    "MODEL_ONLY",
    "NOTHING",
    "FileMatch",
    "Matched",
    "ProviderRef",
    "SeenPatient",
    "match_file",
    "named_codes",
    "named_codes_text",
    "note_visit_code",
    "parsed_day",
    "seen_patient",
    "stated_codes",
]

NPI_MATCH = 0.99
LISTED_PROVIDER = 0.9
DATE_ON_PAGE = 0.95
DATE_IN_NAME = 0.85
DATES_DISAGREE = 0.6
LABELLED_PLACE = 0.95
PROVIDER_PLACE = 0.8
QUOTED_PATIENT = 0.9
MODEL_ONLY = 0.6
CHECK_BELOW = 0.8


@dataclass(frozen=True)
class ProviderRef:
    id: str
    name: str
    npi: str | None
    place_code: str | None


@dataclass(frozen=True)
class Matched[T]:
    value: T | None
    confidence: float


NOTHING: Matched = Matched(None, 0.0)


@dataclass(frozen=True)
class FileMatch:
    provider: Matched[str]
    service_date: Matched[date]
    place: Matched[str]
    patient: Matched[str]
    birth_date: date | None = None

    @property
    def confidence(self) -> float:
        return min(self.provider.confidence, self.service_date.confidence, self.place.confidence)

    @property
    def to_check(self) -> list[str]:
        placement = {"provider": self.provider, "service_date": self.service_date, "place": self.place}
        return [name for name, found in placement.items() if found.confidence < CHECK_BELOW]

    @property
    def place_read(self) -> bool:
        return self.place.confidence == LABELLED_PLACE


@dataclass(frozen=True)
class SeenPatient:
    name: str | None
    birth_date: date | None


UNREAD = FileMatch(NOTHING, NOTHING, NOTHING, NOTHING)


def match_file(
    answer: FileFieldsAnswer | None,
    providers: Sequence[ProviderRef],
    places: Mapping[str, str],
    *,
    today: date,
) -> FileMatch:
    if answer is None:
        return UNREAD
    provider = _provider(answer.provider, providers)
    chosen = next((item for item in providers if item.id == provider.value), None)
    return FileMatch(
        provider=provider,
        service_date=_service_date(answer.serviceDate, today),
        place=_place(answer.place, places, chosen),
        patient=_patient(answer.patient),
        birth_date=_birth_date(answer.patient, today),
    )


def seen_patient(answer: FileFieldsAnswer | None, *, on: date) -> SeenPatient:
    found = match_file(answer, (), {}, today=on)
    name = found.patient.value if found.patient.confidence >= CHECK_BELOW else None
    return SeenPatient(name, found.birth_date)


def parsed_day(text: str) -> date | None:
    try:
        return date.fromisoformat(text.strip())
    except ValueError:
        return None


def stated_codes(answer: FileFieldsAnswer | None) -> tuple[WrittenCode, ...]:
    return _codes(answer, lambda item: item.found == ON_PAGE and _quotes_code(item))


def named_codes(answer: FileFieldsAnswer | None) -> tuple[WrittenCode, ...]:
    return _codes(answer, lambda item: item.named and _quotes_code(item))


def named_codes_text(answer: FileFieldsAnswer | None) -> str | None:
    texts = (Code(item.code, "CPT", item.modifiers).as_text() for item in named_codes(answer))
    return ", ".join(dict.fromkeys(texts)) or None


def note_visit_code(answer: FileFieldsAnswer | None) -> Code | None:
    return visit_code_of(stated_codes(answer))


def _provider(found: ProviderAnswer, providers: Sequence[ProviderRef]) -> Matched[str]:
    listed = next((item for item in providers if item.id == found.id.strip()), None)
    by_npi = _by_npi(found, providers)
    if by_npi is not None and (listed is None or listed.id == by_npi.id):
        return Matched(by_npi.id, NPI_MATCH)
    if listed is not None and by_npi is None and found.quoted and not _npi_differs(found, listed):
        return Matched(listed.id, LISTED_PROVIDER)
    chosen = by_npi or listed
    return Matched(chosen.id, MODEL_ONLY) if chosen is not None else NOTHING


def _by_npi(found: ProviderAnswer, providers: Sequence[ProviderRef]) -> ProviderRef | None:
    npi = found.npi.strip()
    if not npi or not found.quoted or npi not in found.quote:
        return None
    return next((item for item in providers if item.npi == npi), None)


def _npi_differs(found: ProviderAnswer, listed: ProviderRef) -> bool:
    npi = found.npi.strip()
    return bool(npi) and npi != (listed.npi or "").strip()


def _service_date(found: DateAnswer, today: date) -> Matched[date]:
    day = parsed_day(found.date)
    if day is None or day > today:
        return NOTHING
    if found.disagrees:
        return Matched(day, DATES_DISAGREE)
    if not _quotes_day(found.quote, day):
        return Matched(day, MODEL_ONLY)
    if found.found == ON_PAGE:
        return Matched(day, DATE_ON_PAGE)
    return Matched(day, DATE_IN_NAME if found.found == IN_NAME else MODEL_ONLY)


def _place(found: PlaceAnswer, places: Mapping[str, str], provider: ProviderRef | None) -> Matched[str]:
    code = found.code.strip()
    if code in places and found.quoted:
        return Matched(code, LABELLED_PLACE)
    if provider is not None and provider.place_code in places:
        return Matched(provider.place_code, PROVIDER_PLACE)
    return Matched(code, MODEL_ONLY) if code in places else NOTHING


def _patient(found: PatientAnswer) -> Matched[str]:
    name = " ".join(found.name.split())
    if not name:
        return NOTHING
    shown = name.title() if name.isupper() or name.islower() else name
    return Matched(shown, QUOTED_PATIENT if found.quoted else MODEL_ONLY)


def _birth_date(found: PatientAnswer, today: date) -> date | None:
    day = parsed_day(found.birthDate)
    return day if day is not None and day <= today and found.quoted else None


def _quotes_day(quote: str, day: date) -> bool:
    words = folded_words(quote)
    numbers = {int(lead) for word in words if (lead := _leading_digits(word))}
    return f"{day.year:04d}" in words and day.day in numbers


def _leading_digits(word: str) -> str:
    return word[: len(word) - len(word.lstrip(digits))]


def _quotes_code(item: CodeAnswer) -> bool:
    return item.code.strip().casefold() in folded_words(item.quote)


def _codes(answer: FileFieldsAnswer | None, kept: Callable[[CodeAnswer], bool]) -> tuple[WrittenCode, ...]:
    if answer is None:
        return ()
    day = parsed_day(answer.serviceDate.date)
    found = [(item.code.strip().upper(), item) for item in answer.billedCodes if kept(item)]
    return tuple(
        WrittenCode(code, visit_modifiers(item.modifiers), item.quote) for code, item in found if is_cms_code(code, day)
    )
