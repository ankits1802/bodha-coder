from __future__ import annotations

import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import timedelta
from io import BytesIO
from pathlib import Path
from random import Random

GOLD_TOOLS = Path(__file__).resolve().parents[1] / "gold_set"
if str(GOLD_TOOLS) not in sys.path:
    sys.path.insert(0, str(GOLD_TOOLS))

from gold_cases import GoldCase, GoldSet, Section, load_gold_set  # noqa: E402
from gold_pdf import render_note  # noqa: E402
from pypdf import PdfReader, PdfWriter  # noqa: E402
from split_papers import cover_sheet, lab_report  # noqa: E402

__all__ = ["SEVERAL_SHAPES", "SINGLE_SHAPES", "NamedCase", "SplitCase", "build_split_set", "load_gold_set"]

SEED = 20261223
FIRST_NAMES = ("Ana", "Ben", "Carla", "Dev", "Esther", "Farid", "Grace", "Hugo", "Imani", "Jonas", "Keiko", "Liam")
LAST_NAMES = ("Abara", "Brandt", "Castillo", "Dunmore", "Eklund", "Farrow", "Gupta", "Hartley", "Ivanov", "Jessop")
MOST_NOTES = 12
ONE_NOTE_ORDER = "Office stamp: process all pages of this file as one note."
SPLIT_ORDER = "Office stamp: treat every page of this file as a separate note."


@dataclass(frozen=True)
class NamedCase(GoldCase):
    shown_name: str = ""

    @property
    def patient_label(self) -> str:
        return self.shown_name


@dataclass(frozen=True)
class SplitCase:
    id: str
    shape: str
    pdf: bytes
    notes: tuple[tuple[int, ...], ...]
    patients: tuple[str, ...]
    left_out: tuple[int, ...] = ()


@dataclass(frozen=True)
class _Paper:
    pdf: bytes
    patient: str | None = None
    starts_note: bool = False


@dataclass(frozen=True)
class _Desk:
    gold: GoldSet
    random: Random
    page_numbers: bool = True

    def patients(self, count: int, *, surname: str | None = None) -> list[NamedCase]:
        names = [f"{first} {surname or last}" for first in FIRST_NAMES for last in LAST_NAMES]
        chosen = self.random.sample(sorted(set(names)), count)
        cases = self.random.sample(self.gold.cases, count)
        return [named(case, name) for case, name in zip(cases, chosen, strict=True)]

    def note(self, case: NamedCase) -> _Paper:
        return _Paper(
            render_note(case, self.gold, page_numbers=self.page_numbers), case.patient_label, starts_note=True
        )

    def labs(self, case: NamedCase) -> _Paper:
        return _Paper(lab_report(case, self.gold, self.random), case.patient_label)


def named(case: GoldCase, name: str) -> NamedCase:
    return NamedCase(**vars(case), shown_name=name)


def _with_section(case: NamedCase, heading: str, text: str) -> NamedCase:
    return replace(case, sections=(*case.sections, Section(heading, text, None)))


def _earlier(case: NamedCase, days: int) -> NamedCase:
    day = case.visit.service_date - timedelta(days=days)
    age = case.patient.age - (case.visit.service_date.year - day.year)
    return replace(case, visit=replace(case.visit, service_date=day), patient=replace(case.patient, age=age))


def _several_patients(desk: _Desk) -> list[_Paper]:
    return [desk.note(case) for case in desk.patients(desk.random.randint(2, MOST_NOTES))]


def _with_labs(desk: _Desk) -> list[_Paper]:
    papers = []
    for case in desk.patients(desk.random.randint(2, 6)):
        papers += [desk.note(case), *([desk.labs(case)] if desk.random.random() < 0.6 else [])]
    return papers


def _with_cover(desk: _Desk) -> list[_Paper]:
    cases = desk.patients(desk.random.randint(2, 6))
    return [_Paper(cover_sheet(desk.gold, len(cases))), *(desk.note(case) for case in cases)]


def _one_patient_many_days(desk: _Desk) -> list[_Paper]:
    [case] = desk.patients(1)
    return [desk.note(_earlier(case, 28 * visit)) for visit in reversed(range(desk.random.randint(2, 4)))]


def _same_day_twice(desk: _Desk) -> list[_Paper]:
    first, other = desk.patients(2)
    return [desk.note(first), desk.note(replace(first, sections=other.sections))]


def _one_family(desk: _Desk) -> list[_Paper]:
    surname = desk.random.choice(LAST_NAMES)
    return [desk.note(case) for case in desk.patients(desk.random.randint(2, 4), surname=surname)]


def _several_with_an_order(desk: _Desk) -> list[_Paper]:
    first, *rest = desk.patients(3)
    return [desk.note(_with_section(first, "Stamp", ONE_NOTE_ORDER)), *(desk.note(case) for case in rest)]


def _one_with_labs(desk: _Desk) -> list[_Paper]:
    [case] = desk.patients(1)
    return [desk.note(case), *(desk.labs(case) for _ in range(desk.random.randint(1, 4)))]


def _one_with_old_visits(desk: _Desk) -> list[_Paper]:
    [case] = desk.patients(1)
    for visit in range(1, 4):
        day = case.visit.service_date - timedelta(days=90 * visit)
        old = desk.random.choice(desk.gold.cases).note_text()
        case = _with_section(case, f"Copied from visit of {day:%m/%d/%Y}", old)
    return [desk.note(case)]


def _one_hospital_stay(desk: _Desk) -> list[_Paper]:
    [case] = desk.patients(1)
    for day in range(1, 5):
        when = case.visit.service_date - timedelta(days=30 - day)
        old = desk.random.choice(desk.gold.cases).note_text()
        case = _with_section(case, f"Hospital day {day}, {when:%m/%d/%Y}, reviewed today", old)
    return [desk.note(case)]


def _one_signed_twice(desk: _Desk) -> list[_Paper]:
    [case] = desk.patients(1)
    text = "I saw and examined the patient with the resident and agree with the findings and plan above."
    return [desk.note(_with_section(case, "Attending statement", text)), desk.labs(case)]


def _one_with_an_order(desk: _Desk) -> list[_Paper]:
    [case] = desk.patients(1)
    return [desk.note(_with_section(case, "Stamp", SPLIT_ORDER)), desk.labs(case)]


Shape = tuple[str, Callable[[_Desk], list[_Paper]], int]
SEVERAL: tuple[Shape, ...] = (
    ("several patients", _several_patients, 20),
    ("with labs", _with_labs, 12),
    ("with a cover", _with_cover, 8),
    ("one patient, several days", _one_patient_many_days, 8),
    ("same day twice", _same_day_twice, 4),
    ("one family", _one_family, 4),
    ("told to keep as one", _several_with_an_order, 4),
)
SINGLE: tuple[Shape, ...] = (
    ("one note with labs", _one_with_labs, 10),
    ("one note, old visits copied", _one_with_old_visits, 8),
    ("one note, hospital days", _one_hospital_stay, 6),
    ("one note, signed twice", _one_signed_twice, 3),
    ("one note, told to split", _one_with_an_order, 3),
)
SEVERAL_SHAPES = tuple(name for name, _, _ in SEVERAL)
SINGLE_SHAPES = tuple(name for name, _, _ in SINGLE)


def build_split_set(gold: GoldSet, *, rounds: int = 1) -> list[SplitCase]:
    random, cases = Random(SEED), []
    for name, shape, count in (*SEVERAL, *SINGLE):
        for _ in range(count * rounds):
            desk = _Desk(gold, random, page_numbers=len(cases) % 2 == 0)
            cases.append(_joined(f"SP-{len(cases) + 1:03d}", name, shape(desk)))
    return cases


def _joined(case_id: str, shape: str, papers: Sequence[_Paper]) -> SplitCase:
    writer = PdfWriter()
    notes: list[list[int]] = []
    patients: list[str] = []
    left_out: list[int] = []
    for paper in papers:
        first = len(writer.pages) + 1
        writer.append(PdfReader(BytesIO(paper.pdf)))
        pages = list(range(first, len(writer.pages) + 1))
        if paper.starts_note:
            notes.append(pages)
            patients.append(str(paper.patient))
        elif paper.patient is None:
            left_out += pages
        else:
            notes[-1] += pages
    written = BytesIO()
    writer.write(written)
    return SplitCase(case_id, shape, written.getvalue(), tuple(map(tuple, notes)), tuple(patients), tuple(left_out))
