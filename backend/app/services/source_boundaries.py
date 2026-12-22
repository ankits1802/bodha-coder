from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from itertools import count, pairwise
from typing import Literal

from app.ai.note_boundaries import LEFT_OUT, PageAnswer
from app.services.remittance_matching import same_patient
from app.services.upload_matching import parsed_day

__all__ = ["BoundaryProblem", "ProposedNote", "ProposedSplit", "proposed_split"]

BoundaryProblem = Literal["shared_page", "readings_differ", "pages_apart", "other_patient", "same_visit"]


@dataclass(frozen=True)
class ProposedNote:
    pages: tuple[int, ...]
    patient: str | None
    birth_date: date | None
    service_date: date | None
    provider: str | None
    problems: tuple[BoundaryProblem, ...] = ()


@dataclass(frozen=True)
class ProposedSplit:
    notes: tuple[ProposedNote, ...]
    left_out: tuple[int, ...]

    @property
    def needs_check(self) -> bool:
        return any(note.problems for note in self.notes)


@dataclass(frozen=True)
class _Joined:
    notes: Mapping[int, int]
    answers: Mapping[int, PageAnswer]
    unsure: frozenset[int]


def proposed_split(readings: Sequence[Sequence[PageAnswer]], *, today: date) -> ProposedSplit:
    joined = _joined(readings)
    grouped: dict[int, list[int]] = {}
    for page, note in sorted(joined.notes.items()):
        grouped.setdefault(note, []).append(page)
    left_out = tuple(grouped.pop(LEFT_OUT, ()))
    notes = [_note(pages, joined, left_out, today) for pages in grouped.values()]
    return ProposedSplit(_with_same_visits(notes), left_out)


def _joined(readings: Sequence[Sequence[PageAnswer]]) -> _Joined:
    notes: dict[int, int] = {}
    answers: dict[int, PageAnswer] = {}
    unsure: set[int] = set()
    numbers = count(LEFT_OUT + 1)
    for reading in readings:
        names = _names_in(reading, notes)
        for item in reading:
            if item.note not in names:
                names[item.note] = next(numbers)
            if notes.setdefault(item.page, names[item.note]) != names[item.note]:
                unsure.add(item.page)
            if notes[item.page] == LEFT_OUT:
                notes[item.page], answers[item.page] = names[item.note], item
            answers.setdefault(item.page, item)
    return _Joined(notes, answers, frozenset(unsure))


def _names_in(reading: Sequence[PageAnswer], notes: Mapping[int, int]) -> dict[int, int]:
    names = {LEFT_OUT: LEFT_OUT}
    for item in reading:
        known = notes.get(item.page, LEFT_OUT)
        if known != LEFT_OUT and known not in names.values():
            names.setdefault(item.note, known)
    return names


def _note(pages: Sequence[int], joined: _Joined, left_out: Sequence[int], today: date) -> ProposedNote:
    answers = [joined.answers[page] for page in pages]
    first = {name: _first(answers, name) for name in ("patient", "provider")}
    birth, day = _first_day(answers, "birthDate", today), _first_day(answers, "serviceDate", today)
    note = ProposedNote(tuple(pages), first["patient"], birth, day, first["provider"])
    inside = set(range(pages[0], pages[-1] + 1)) - set(pages) - set(left_out)
    problems: dict[BoundaryProblem, bool] = {
        "shared_page": any(answer.secondNote for answer in answers),
        "readings_differ": any(page in joined.unsure for page in pages),
        "pages_apart": bool(inside),
        "other_patient": any(_names_another(answer, note, today) for answer in answers),
    }
    return replace(note, problems=tuple(name for name, holds in problems.items() if holds))


def _first(answers: Sequence[PageAnswer], name: Literal["patient", "provider"]) -> str | None:
    return next((value for answer in answers if (value := getattr(answer, name).value.strip())), None)


def _first_day(answers: Sequence[PageAnswer], name: Literal["birthDate", "serviceDate"], today: date) -> date | None:
    return next((day for answer in answers if (day := _day(getattr(answer, name).value, today))), None)


def _day(text: str, today: date) -> date | None:
    day = parsed_day(text)
    return day if day is not None and day <= today else None


def _names_another(answer: PageAnswer, note: ProposedNote, today: date) -> bool:
    named = answer.patient.value.strip()
    if not named or note.patient is None:
        return False
    return not same_patient(named, _day(answer.birthDate.value, today), note.patient, note.birth_date)


def _with_same_visits(notes: Sequence[ProposedNote]) -> tuple[ProposedNote, ...]:
    repeated = {second for first, second in pairwise(range(len(notes))) if _may_be_one(notes[first], notes[second])}
    return tuple(
        replace(note, problems=(*note.problems, "same_visit")) if index in repeated else note
        for index, note in enumerate(notes)
    )


def _may_be_one(first: ProposedNote, second: ProposedNote) -> bool:
    if first.patient is None or second.patient is None:
        return True
    if not same_patient(first.patient, first.birth_date, second.patient, second.birth_date):
        return False
    return None in (first.service_date, second.service_date) or first.service_date == second.service_date
