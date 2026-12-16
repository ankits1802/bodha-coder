from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from itertools import takewhile

from sqlalchemy import ColumnElement, distinct, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.calendar import calendar_day
from app.core.db import hold_transaction_lock
from app.core.passages import ASSESSMENT_PLAN, EXAM, HPI, ROS, TIME
from app.models import Note, NoteText, Passage, PassageCluster, PassageNote, Provider
from app.services.audit_guard import in_scope
from app.services.copied_text_window import practice_window_days
from app.services.finding import COPIED_TEXT_SOURCE, Finding
from app.services.passage_index import LOCK_PREFIX

__all__ = [
    "CARRIED_FORWARD",
    "CARRIED_VISITS",
    "FINDING_SOURCE",
    "SAME_PASSAGE",
    "SAME_PATIENTS",
    "TIME_PATIENTS",
    "TIME_STATEMENT",
    "Member",
    "OwnPassage",
    "Signal",
    "Spread",
    "Visit",
    "copied_text_findings",
    "count_new_patterns",
    "is_templated_time",
    "mark_crossings",
    "note_signals",
    "open_clusters",
]

SAME_PATIENTS = 3
CARRIED_VISITS = 3
TIME_PATIENTS = 3
SAME_PASSAGE, CARRIED_FORWARD, TIME_STATEMENT = "same_passage", "carried_forward", "time_statement"
HIGH, MEDIUM = "High", "Medium"
HIGH_SECTIONS = (HPI, ASSESSMENT_PLAN)
CARRIED_SECTIONS = (HPI, ASSESSMENT_PLAN)
FINDING_SOURCE = COPIED_TEXT_SOURCE
SECTION_WORDS = {
    HPI: "history of present illness",
    ROS: "review of systems",
    EXAM: "exam",
    ASSESSMENT_PLAN: "assessment and plan",
    TIME: "time statement",
}
REASONS = {
    SAME_PASSAGE: "The same text in many patients' notes is what cloned-documentation audits look for. "
    "Check that it describes this visit.",
    CARRIED_FORWARD: "Text carried forward unchanged visit after visit is what cloned-documentation audits look for. "
    "Check that it describes this visit.",
    TIME_STATEMENT: "A time statement repeated word for word across patients reads as a template, "
    "so the time it states is not verified.",
}
UNNAMED_PROVIDER = "this provider"


@dataclass(frozen=True)
class OwnPassage:
    cluster_id: int
    section: str
    start: int
    end: int


@dataclass(frozen=True)
class Visit:
    note_ref: int
    provider_id: str
    patient_key: int | None
    service_date: date


@dataclass(frozen=True)
class Member:
    cluster_id: int
    section: str
    visit: Visit


@dataclass(frozen=True)
class Spread:
    notes: int
    patients: int
    others: int
    since: date


@dataclass(frozen=True)
class Signal:
    kind: str
    passage: OwnPassage
    notes: int
    patients: int
    others: int
    since: date
    severity: str


@dataclass(frozen=True)
class Reviewed:
    row: PassageNote
    signals: list[Signal]
    window_days: int
    project_id: str | None = None

    @property
    def regular(self) -> bool:
        return self.project_id is None


def open_clusters() -> tuple[ColumnElement[bool], ...]:
    return (PassageCluster.template.is_(False), PassageCluster.approved_at.is_(None))


def note_signals(
    visit: Visit,
    own: Sequence[OwnPassage],
    spreads: Mapping[int, Spread],
    members: Sequence[Member],
    history: Sequence[Visit],
) -> list[Signal]:
    found: dict[tuple[str, int], Signal] = {}
    for passage in own:
        spread = spreads.get(passage.cluster_id, Spread(0, 0, 0, visit.service_date))
        in_cluster = [member for member in members if member.cluster_id == passage.cluster_id]
        for signal in _passage_signals(passage, spread, in_cluster, history):
            found.setdefault((signal.kind, passage.cluster_id), signal)
    return list(found.values())


async def copied_text_findings(db: AsyncSession, note: Note, *, at: datetime) -> list[Finding]:
    reviewed = await _signals_for(db, note.id)
    if reviewed is None or not reviewed.signals:
        return []
    row = reviewed.row
    if reviewed.regular:
        await _mark_crossed(db, row.practice_id, {signal.passage.cluster_id for signal in reviewed.signals}, at)
    text = await db.scalar(
        select(NoteText.text).where(NoteText.note_id == note.id, NoteText.revision == row.text_revision)
    )
    provider = await db.scalar(select(Provider.name).where(Provider.id == row.provider_id)) or UNNAMED_PROVIDER
    return [_finding(signal, provider, text or "", reviewed) for signal in reviewed.signals]


async def count_new_patterns(db: AsyncSession, practice_id: str, *, since: datetime) -> int:
    if since.tzinfo is None:
        raise ValueError("since must carry a time zone")
    counted = await db.scalar(
        select(func.count())
        .select_from(PassageCluster)
        .where(PassageCluster.practice_id == practice_id, PassageCluster.flagged_at >= since, *open_clusters())
    )
    return counted or 0


async def is_templated_time(db: AsyncSession, note_id: str) -> bool:
    reviewed = await _signals_for(db, note_id)
    return reviewed is not None and any(signal.kind == TIME_STATEMENT for signal in reviewed.signals)


async def mark_crossings(db: AsyncSession, note_id: str, *, at: datetime) -> int:
    reviewed = await _signals_for(db, note_id)
    if reviewed is None or not reviewed.regular:
        return 0
    crossed = {signal.passage.cluster_id for signal in reviewed.signals}
    await _mark_crossed(db, reviewed.row.practice_id, crossed, at)
    return len(crossed)


def _passage_signals(
    passage: OwnPassage, spread: Spread, members: Sequence[Member], history: Sequence[Visit]
) -> list[Signal]:
    counts = (spread.notes, spread.patients, spread.others, spread.since)
    if passage.section == TIME:
        timed = spread.patients >= TIME_PATIENTS
        return [Signal(TIME_STATEMENT, passage, *counts, MEDIUM)] if timed else []
    found = []
    if spread.patients >= SAME_PATIENTS:
        severity = HIGH if passage.section in HIGH_SECTIONS else MEDIUM
        found.append(Signal(SAME_PASSAGE, passage, *counts, severity))
    run = _carried(members, history) if passage.section in CARRIED_SECTIONS else []
    if len(run) >= CARRIED_VISITS:
        found.append(Signal(CARRIED_FORWARD, passage, len(run), 1, 0, run[-1].service_date, HIGH))
    return found


def _carried(members: Sequence[Member], history: Sequence[Visit]) -> list[Visit]:
    holding = {member.visit.note_ref for member in members if member.section in CARRIED_SECTIONS}
    return list(takewhile(lambda seen: seen.note_ref in holding, history))


async def _signals_for(db: AsyncSession, note_id: str) -> Reviewed | None:
    found = (
        await db.execute(
            select(PassageNote, Note.project_id)
            .join(Note, Note.id == PassageNote.note_id)
            .where(PassageNote.note_id == note_id)
        )
    ).first()
    if found is None:
        return None
    row, project_id = found
    window_days = await practice_window_days(db, row.practice_id)
    own = await _own_passages(db, row.id)
    if not own:
        return Reviewed(row, [], window_days, project_id)
    history = await _history(db, row, project_id)
    clusters = {passage.cluster_id for passage in own}
    spreads = await _spreads(db, row, clusters, (window_days, project_id))
    members = await _members(db, clusters, history, project_id)
    signals = note_signals(_visit_of(row), own, spreads, members, history)
    return Reviewed(row, signals, window_days, project_id)


async def _own_passages(db: AsyncSession, note_ref: int) -> list[OwnPassage]:
    rows = await db.execute(
        select(Passage.cluster_id, Passage.section, Passage.start_offset, Passage.end_offset)
        .join(PassageCluster, PassageCluster.id == Passage.cluster_id)
        .where(Passage.note_ref == note_ref, *open_clusters())
        .order_by(Passage.ordinal)
    )
    return [OwnPassage(*found) for found in rows.all()]


async def _history(db: AsyncSession, row: PassageNote, project_id: str | None) -> list[Visit]:
    if row.patient_key is None:
        return [_visit_of(row)]
    rows = await db.execute(
        select(PassageNote.id, PassageNote.provider_id, PassageNote.patient_key, PassageNote.service_date)
        .join(Note, Note.id == PassageNote.note_id)
        .where(
            PassageNote.practice_id == row.practice_id,
            PassageNote.patient_key == row.patient_key,
            PassageNote.service_date <= row.service_date,
            in_scope(project_id),
        )
        .order_by(PassageNote.service_date.desc(), PassageNote.id.desc())
    )
    visits = [Visit(*found) for found in rows.all()]
    position = next((index for index, seen in enumerate(visits) if seen.note_ref == row.id), None)
    return visits[position:] if position is not None else [_visit_of(row)]


async def _spreads(
    db: AsyncSession, row: PassageNote, clusters: set[int], scope: tuple[int, str | None]
) -> dict[int, Spread]:
    window_days, project_id = scope
    other = PassageNote.patient_key.is_distinct_from(row.patient_key)
    rows = await db.execute(
        select(
            Passage.cluster_id,
            func.count(distinct(PassageNote.id)),
            func.count(distinct(PassageNote.patient_key)),
            func.count(distinct(PassageNote.patient_key)).filter(other),
            func.min(PassageNote.service_date).filter(other),
        )
        .join(PassageNote, PassageNote.id == Passage.note_ref)
        .join(Note, Note.id == PassageNote.note_id)
        .where(
            Passage.cluster_id.in_(clusters),
            PassageNote.provider_id == row.provider_id,
            PassageNote.service_date.between(row.service_date - timedelta(days=window_days), row.service_date),
            PassageNote.patient_key.is_not(None),
            in_scope(project_id),
        )
        .group_by(Passage.cluster_id)
    )
    return {
        cluster: Spread(notes, patients, others, since or row.service_date)
        for cluster, notes, patients, others, since in rows.all()
    }


async def _members(db: AsyncSession, clusters: set[int], history: list[Visit], project_id: str | None) -> list[Member]:
    rows = await db.execute(
        select(
            Passage.cluster_id,
            Passage.section,
            PassageNote.id,
            PassageNote.provider_id,
            PassageNote.patient_key,
            PassageNote.service_date,
        )
        .join(PassageNote, PassageNote.id == Passage.note_ref)
        .join(Note, Note.id == PassageNote.note_id)
        .where(
            Passage.cluster_id.in_(clusters),
            Passage.note_ref.in_([seen.note_ref for seen in history]),
            in_scope(project_id),
        )
    )
    return [Member(cluster, section, Visit(*facts)) for cluster, section, *facts in rows.all()]


async def _mark_crossed(db: AsyncSession, practice_id: str, cluster_ids: set[int], at: datetime) -> None:
    if cluster_ids:
        await hold_transaction_lock(db, LOCK_PREFIX + practice_id)
        await db.execute(
            update(PassageCluster)
            .where(PassageCluster.id.in_(cluster_ids), PassageCluster.flagged_at.is_(None))
            .values(flagged_at=at)
        )


def _visit_of(row: PassageNote) -> Visit:
    return Visit(row.id, row.provider_id, row.patient_key, row.service_date)


def _finding(signal: Signal, provider: str, text: str, reviewed: Reviewed) -> Finding:
    passage = signal.passage
    quote = text[passage.start : passage.end]
    return Finding(
        kind="audit_risk",
        key=f"{FINDING_SOURCE}:{signal.kind}:{passage.cluster_id}",
        action="info",
        title=_title(signal, provider),
        reasoning=REASONS[signal.kind],
        evidence=(quote,) if quote.strip() else (),
        severity=signal.severity,
        detail={
            "source": FINDING_SOURCE,
            "signal": signal.kind,
            "cluster_id": passage.cluster_id,
            "section": passage.section,
            "start": passage.start,
            "end": passage.end,
            "text_revision": reviewed.row.text_revision,
            "window_days": reviewed.window_days,
            "notes": signal.notes,
            "patients": signal.patients,
            "since": signal.since.isoformat(),
        },
        default_choice="keep",
    )


def _title(signal: Signal, provider: str) -> str:
    section = SECTION_WORDS[signal.passage.section]
    day = calendar_day(signal.since)
    if signal.kind == CARRIED_FORWARD:
        earlier = signal.notes - 1
        return f"This {section} is carried forward unchanged from the patient's {earlier} previous visits since {day}"
    others = f"{signal.others} other patients' notes by {provider} since {day}"
    if signal.kind == TIME_STATEMENT:
        return f"This time statement appears word for word in {others}"
    return f"This {section} also appears in {others}"
