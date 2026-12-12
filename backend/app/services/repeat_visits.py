from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.codes.billing_codes import Code
from app.codes.icd import format_icd
from app.core.fingerprints import is_near
from app.core.passages import ASSESSMENT_PLAN
from app.models import VOIDED, Note, NoteText, Passage, PassageNote, Practice, Provider
from app.services.audit_guard import in_scope
from app.services.code_sets import latest_codes_for
from app.services.finding import REPEAT_VISIT_SOURCE, Finding
from app.services.repeat_visit_settings import (
    RepeatWindow,
    days_text,
    is_skipped,
    longest_days,
    repeat_settings,
    windows_for,
)

__all__ = [
    "FINDING_SOURCE",
    "PlanPassage",
    "RepeatSignal",
    "Visit",
    "WindowCount",
    "primary_diagnosis",
    "repeat_signal",
    "repeat_visit_findings",
    "same_plan",
]

FINDING_SOURCE = REPEAT_VISIT_SOURCE
SEVERITY = "Medium"
REASONING = (
    "Visits this close together for one problem with an unchanged assessment and plan are what "
    "medical-necessity reviews look for. Check that the note shows why this visit was needed."
)


@dataclass(frozen=True)
class Visit:
    note_ref: int
    service_date: date
    diagnosis: str | None


@dataclass(frozen=True)
class WindowCount:
    window: RepeatWindow
    seen: int

    @property
    def reached(self) -> bool:
        return self.seen >= self.window.visits


@dataclass(frozen=True)
class RepeatSignal:
    diagnosis: str
    counts: tuple[WindowCount, ...]
    reported: WindowCount
    dates: tuple[date, ...]
    previous: Visit


@dataclass(frozen=True)
class PlanPassage:
    start: int
    end: int
    exact: int
    simhash: int


def primary_diagnosis(codes: Iterable[Code]) -> str | None:
    first = next((code for code in codes if code.type == "ICD-10"), None)
    return format_icd(first.code) if first is not None else None


def repeat_signal(visit: Visit, visits: Sequence[Visit], windows: Sequence[RepeatWindow]) -> RepeatSignal | None:
    if visit.diagnosis is None:
        return None
    by_ref = {seen.note_ref: seen for seen in visits} | {visit.note_ref: visit}
    same = sorted((seen for seen in by_ref.values() if _same_problem(seen, visit)), key=_order)
    counts = tuple(WindowCount(window, len(_within(same, visit, window))) for window in sorted(windows))
    reported = next((count for count in counts if count.reached), None)
    earlier = [seen for seen in same if seen.note_ref != visit.note_ref]
    if reported is None or not earlier:
        return None
    dates = tuple(seen.service_date for seen in _within(same, visit, reported.window))
    return RepeatSignal(visit.diagnosis, counts, reported, dates, earlier[-1])


def same_plan(current: Sequence[PlanPassage], previous: Sequence[PlanPassage]) -> bool:
    if not current or not previous:
        return False
    return all(_held(passage, previous) for passage in current) and all(_held(passage, current) for passage in previous)


async def repeat_visit_findings(db: AsyncSession, note: Note, billed: Sequence[Code]) -> list[Finding]:
    diagnosis = primary_diagnosis(billed)
    row = await db.scalar(select(PassageNote).where(PassageNote.note_id == note.id))
    if diagnosis is None or row is None or row.patient_key is None:
        return []
    settings = repeat_settings(await db.get_one(Practice, row.practice_id))
    windows = windows_for(settings, note.place_code)
    provider = await db.get_one(Provider, row.provider_id)
    if not windows or is_skipped(settings, provider.specialty):
        return []
    visit = Visit(row.id, row.service_date, diagnosis)
    signal = repeat_signal(visit, await _visits(db, row, windows, note.project_id), windows)
    if signal is None:
        return []
    plans = await _plans(db, (row.id, signal.previous.note_ref))
    own = plans.get(row.id, [])
    if not same_plan(own, plans.get(signal.previous.note_ref, [])):
        return []
    text = await db.scalar(
        select(NoteText.text).where(NoteText.note_id == note.id, NoteText.revision == row.text_revision)
    )
    return [_finding(signal, own, text or "", row.text_revision)]


def _same_problem(seen: Visit, visit: Visit) -> bool:
    return seen.diagnosis == visit.diagnosis and seen.service_date <= visit.service_date


def _order(seen: Visit) -> tuple[date, int]:
    return seen.service_date, seen.note_ref


def _within(visits: Sequence[Visit], visit: Visit, window: RepeatWindow) -> list[Visit]:
    start = visit.service_date - timedelta(days=window.days - 1)
    return [seen for seen in visits if start <= seen.service_date <= visit.service_date]


def _held(passage: PlanPassage, others: Sequence[PlanPassage]) -> bool:
    return any(passage.exact == other.exact or is_near(passage.simhash, other.simhash) for other in others)


async def _visits(
    db: AsyncSession, row: PassageNote, windows: Sequence[RepeatWindow], project_id: str | None
) -> list[Visit]:
    start = row.service_date - timedelta(days=longest_days(windows) - 1)
    found = await db.execute(
        select(PassageNote.id, PassageNote.note_id, PassageNote.service_date)
        .join(Note, Note.id == PassageNote.note_id)
        .where(
            PassageNote.practice_id == row.practice_id,
            PassageNote.provider_id == row.provider_id,
            PassageNote.patient_key == row.patient_key,
            PassageNote.service_date.between(start, row.service_date),
            Note.status != VOIDED,
            in_scope(project_id),
        )
    )
    rows = found.all()
    billed = await latest_codes_for(db, "billed", [note_id for _, note_id, _ in rows])
    return [Visit(ref, day, primary_diagnosis(billed.get(note_id, ()))) for ref, note_id, day in rows]


async def _plans(db: AsyncSession, note_refs: Sequence[int]) -> dict[int, list[PlanPassage]]:
    found = await db.execute(
        select(Passage.note_ref, Passage.start_offset, Passage.end_offset, Passage.exact_hash, Passage.simhash)
        .where(Passage.note_ref.in_(note_refs), Passage.section == ASSESSMENT_PLAN)
        .order_by(Passage.note_ref, Passage.ordinal)
    )
    plans: dict[int, list[PlanPassage]] = {}
    for note_ref, *facts in found.all():
        plans.setdefault(note_ref, []).append(PlanPassage(*facts))
    return plans


def _finding(signal: RepeatSignal, plan: Sequence[PlanPassage], text: str, revision: int) -> Finding:
    reported = signal.reported
    quotes = tuple(quote for passage in plan if (quote := text[passage.start : passage.end]).strip())
    return Finding(
        kind="audit_risk",
        key=f"{FINDING_SOURCE}:{signal.diagnosis}",
        action="info",
        title=_title(signal),
        reasoning=REASONING,
        evidence=quotes,
        severity=SEVERITY,
        detail={
            "source": FINDING_SOURCE,
            "code": signal.diagnosis,
            "section": ASSESSMENT_PLAN,
            "days": reported.window.days,
            "seen": reported.seen,
            "dates": [day.isoformat() for day in signal.dates],
            "previous": signal.previous.service_date.isoformat(),
            "windows": [
                {"visits": count.window.visits, "days": count.window.days, "seen": count.seen}
                for count in signal.counts
            ],
            "text_revision": revision,
        },
        default_choice="keep",
    )


def _title(signal: RepeatSignal) -> str:
    within = days_text(signal.reported.window.days)
    return f"Seen {signal.reported.seen} times in {within} for {signal.diagnosis} with the same plan"
