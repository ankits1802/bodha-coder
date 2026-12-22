from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.calendar import month_bounds
from app.core.deps import Actor
from app.core.errors import NotFound
from app.models import VOIDED, Note, NoteText, Passage, PassageCluster, PassageNote, Provider, User, utcnow
from app.services.audit_guard import outside_audits
from app.services.audit_log import record_access, record_activity
from app.services.copied_text import CARRIED_VISITS, SAME_PATIENTS, open_clusters
from app.services.copied_text_window import practice_window_days
from app.services.outside_ai_report import outside_ai_notes

__all__ = [
    "APPROVED_ACTION",
    "NO_PATTERN",
    "Pattern",
    "PatternRow",
    "approve_template",
    "copied_pattern",
    "copied_text_counts",
    "copied_text_month",
    "month_patterns",
]

NO_PATTERN = "no such copied text in this practice"
APPROVED_ACTION = "approved copied text template"


@dataclass(frozen=True)
class PatternRow:
    cluster_id: int
    provider_id: str
    note_id: str
    patient_key: int | None
    service_date: date
    section: str


@dataclass(frozen=True)
class Pattern:
    provider_id: str
    cluster_id: int
    section: str
    notes: int
    patients: int
    first_date: date
    last_date: date
    month_notes: frozenset[str]


def month_patterns(rows: Sequence[PatternRow], first: date, after: date) -> list[Pattern]:
    groups: dict[tuple[str, int], dict[str, PatternRow]] = {}
    for row in sorted(rows, key=lambda row: (row.service_date, row.note_id)):
        groups.setdefault((row.provider_id, row.cluster_id), {}).setdefault(row.note_id, row)
    found = [_pattern(list(notes.values()), first, after) for notes in groups.values()]
    return sorted((pattern for pattern in found if pattern is not None), key=_pattern_order)


async def copied_text_month(db: AsyncSession, actor: Actor, month: str) -> dict[str, Any]:
    first, after = month_bounds(month)
    window_days = await practice_window_days(db, actor.practice_id)
    patterns = await _patterns(db, actor.practice_id, first, after, window_days=window_days)
    drafted = await outside_ai_notes(db, actor.practice_id, first, after)
    names = dict(
        (await db.execute(select(Provider.id, Provider.name).where(Provider.practice_id == actor.practice_id))).all()
    )
    grouped: dict[str, list[Pattern]] = {provider_id: [] for provider_id in drafted}
    for pattern in patterns:
        grouped.setdefault(pattern.provider_id, []).append(pattern)
    providers = [
        _provider_view(provider_id, names.get(provider_id, ""), found, drafted.get(provider_id, []))
        for provider_id, found in grouped.items()
    ]
    providers.sort(key=_provider_order)
    drafted_count = sum(len(notes) for notes in drafted.values())
    detail = f"{len(patterns)} patterns and {drafted_count} outside AI notes in {month}"
    record_access(
        db, actor, "listed copied text", detail=detail, seen=[note.id for notes in drafted.values() for note in notes]
    )
    await db.commit()
    return {"month": month, "window_days": window_days, "providers": providers}


async def copied_text_counts(db: AsyncSession, practice_id: str, first: date, after: date) -> dict[str, int]:
    notes: dict[str, set[str]] = {}
    window_days = await practice_window_days(db, practice_id)
    for pattern in await _patterns(db, practice_id, first, after, window_days=window_days):
        notes.setdefault(pattern.provider_id, set()).update(pattern.month_notes)
    return {provider_id: len(found) for provider_id, found in notes.items()}


async def copied_pattern(db: AsyncSession, actor: Actor, cluster_id: int, provider_id: str) -> dict[str, Any]:
    cluster = await _cluster(db, actor, cluster_id)
    rows = await _cluster_rows(db, cluster.id)
    if not rows:
        raise NotFound(NO_PATTERN)
    source = rows[0]
    text = await db.scalar(
        select(NoteText.text).where(NoteText.note_id == source.id, NoteText.revision == source.text_revision)
    )
    notes = {row.id: _note_view(row) for row in rows if row.provider_id == provider_id}
    detail = f"copied text {cluster.id}, {len(notes)} notes"
    record_access(db, actor, "opened copied text", note_id=source.id, detail=detail, seen=notes)
    await db.commit()
    return {
        "cluster_id": cluster.id,
        "section": source.section,
        "passage": (text or "")[source.start_offset : source.end_offset],
        "source_note_id": source.id,
        "approved": cluster.approved_at is not None,
        "notes": list(notes.values()),
    }


async def approve_template(db: AsyncSession, actor: Actor, cluster_id: int) -> dict[str, Any]:
    cluster = await _cluster(db, actor, cluster_id)
    if cluster.approved_at is None:
        cluster.approved_by, cluster.approved_at = actor.user.id, utcnow()
        record_activity(db, actor, APPROVED_ACTION, practice_id=actor.practice_id, detail=f"copied text {cluster.id}")
        await db.commit()
    approver = await db.scalar(select(User.name).where(User.id == cluster.approved_by))
    approved_at = cluster.approved_at
    return {"cluster_id": cluster.id, "approved_at": approved_at.isoformat(), "approved_by_name": approver or ""}


def _pattern(rows: list[PatternRow], first: date, after: date) -> Pattern | None:
    if not any(first <= row.service_date < after for row in rows):
        return None
    visits = Counter(row.patient_key for row in rows if row.patient_key is not None)
    if len(visits) < SAME_PATIENTS and max(visits.values(), default=0) < CARRIED_VISITS:
        return None
    return Pattern(
        provider_id=rows[0].provider_id,
        cluster_id=rows[0].cluster_id,
        section=rows[0].section,
        notes=len(rows),
        patients=len(visits),
        first_date=rows[0].service_date,
        last_date=rows[-1].service_date,
        month_notes=frozenset(row.note_id for row in rows if first <= row.service_date < after),
    )


def _pattern_order(pattern: Pattern) -> tuple[str, date, int]:
    return pattern.provider_id, pattern.first_date, pattern.cluster_id


def _provider_order(row: dict[str, Any]) -> tuple[int, int, str, str]:
    return -len(row["patterns"]), -len(row["outside_ai_notes"]), row["provider_name"], row["provider_id"]


async def _patterns(db: AsyncSession, practice_id: str, first: date, after: date, *, window_days: int) -> list[Pattern]:
    rows = await db.execute(
        select(
            Passage.cluster_id,
            PassageNote.provider_id,
            PassageNote.note_id,
            PassageNote.patient_key,
            PassageNote.service_date,
            Passage.section,
        )
        .join(PassageCluster, PassageCluster.id == Passage.cluster_id)
        .join(PassageNote, PassageNote.id == Passage.note_ref)
        .join(Note, Note.id == PassageNote.note_id)
        .where(
            PassageCluster.practice_id == practice_id,
            PassageCluster.flagged_at.is_not(None),
            *open_clusters(),
            PassageNote.service_date >= first - timedelta(days=window_days),
            PassageNote.service_date < after,
            Note.status != VOIDED,
            outside_audits(),
        )
    )
    return month_patterns([PatternRow(*found) for found in rows.all()], first, after)


async def _cluster_rows(db: AsyncSession, cluster_id: int) -> list[Any]:
    rows = await db.execute(
        select(
            Passage.section,
            Passage.start_offset,
            Passage.end_offset,
            PassageNote.text_revision,
            PassageNote.provider_id,
            Note.id,
            Note.patient_name,
            Note.file_name,
            Note.service_date,
            Note.status,
            Note.lane,
            Note.lane_reason,
            Note.headline,
        )
        .join(PassageNote, PassageNote.id == Passage.note_ref)
        .join(Note, Note.id == PassageNote.note_id)
        .where(Passage.cluster_id == cluster_id, Note.status != VOIDED, outside_audits())
        .order_by(Note.service_date, PassageNote.id, Passage.ordinal)
    )
    return list(rows.all())


async def _cluster(db: AsyncSession, actor: Actor, cluster_id: int) -> PassageCluster:
    cluster = await db.get(PassageCluster, cluster_id)
    if cluster is None or cluster.practice_id != actor.practice_id:
        raise NotFound(NO_PATTERN)
    return cluster


def _provider_view(provider_id: str, name: str, patterns: list[Pattern], drafted: list[Any]) -> dict[str, Any]:
    notes = set().union(*(pattern.month_notes for pattern in patterns))
    return {
        "provider_id": provider_id,
        "provider_name": name,
        "notes": len(notes),
        "outside_ai_notes": [_note_view(row) for row in drafted],
        "patterns": [
            {
                "cluster_id": pattern.cluster_id,
                "section": pattern.section,
                "notes": pattern.notes,
                "patients": pattern.patients,
                "first_date": pattern.first_date.isoformat(),
                "last_date": pattern.last_date.isoformat(),
            }
            for pattern in patterns
        ],
    }


def _note_view(row: Any) -> dict[str, Any]:
    return {
        "id": row.id,
        "patient_name": row.patient_name,
        "file_name": row.file_name,
        "service_date": row.service_date.isoformat(),
        "status": row.status,
        "lane": row.lane,
        "lane_reason": row.lane_reason,
        "headline": row.headline,
    }
