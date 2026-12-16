from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import BigInteger, bindparam, case, delete, distinct, exists, func, or_, select, tuple_, update
from sqlalchemy.dialects.postgresql import ARRAY, array, distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.evidence import stated_time
from app.core.config import get_settings
from app.core.db import exclusive_job, hold_transaction_lock
from app.core.fingerprints import Fingerprint, FingerprintKey, fingerprint, fingerprint_key, is_near, patient_key
from app.core.passages import TIME, StatedTime, name_words, note_passages, time_statements
from app.core.passages import Passage as TextPassage
from app.models import VOIDED, Analysis, Note, NoteText, Passage, PassageCluster, PassageNote

__all__ = [
    "LOCK_PREFIX",
    "PASSAGE_RETENTION_DAYS",
    "TEMPLATE_PROVIDERS",
    "Candidate",
    "document_text",
    "index_note",
    "passage_candidates",
    "practice_key",
    "prune_passages",
]

LOCK_PREFIX = "passages:"
PRUNE_LOCK = "passage prune"
TEMPLATE_PROVIDERS = 3
PASSAGE_RETENTION_DAYS = 180
PRUNE_BATCH = 5_000
DOCUMENT = "document"
BAND_LOOKUP = array([Passage.band_0, Passage.band_1, Passage.band_2, Passage.band_3])
UNCLUSTERED = Passage.cluster_id.is_(None)
SAME_PRINT = (
    Passage.cluster_id,
    Passage.section,
    Passage.exact_hash,
    Passage.simhash,
    case((UNCLUSTERED, Passage.note_ref)),
    case((UNCLUSTERED, Passage.ordinal)),
)


@dataclass
class Candidate:
    note_ref: int
    ordinal: int
    note_id: str
    service_date: date
    section: str
    exact_hash: int
    simhash: int
    cluster_id: int | None


def practice_key(practice_id: str) -> FingerprintKey:
    return fingerprint_key(get_settings().secret_key, practice_id)


async def document_text(db: AsyncSession, note_id: str) -> NoteText | None:
    return await db.scalar(
        select(NoteText)
        .where(NoteText.note_id == note_id, NoteText.source == DOCUMENT)
        .order_by(NoteText.revision.desc())
        .limit(1)
    )


async def index_note(db: AsyncSession, note: Note, *, refresh: bool = False) -> PassageNote | None:
    text = await document_text(db, note.id)
    if text is None:
        return None
    key = practice_key(note.practice_id)
    await hold_transaction_lock(db, LOCK_PREFIX + note.practice_id)
    indexed = await db.scalar(select(PassageNote).where(PassageNote.note_id == note.id))
    fresh = refresh or indexed is None or indexed.text_revision != text.revision
    if indexed is None:
        indexed = PassageNote(note_id=note.id, practice_id=note.practice_id, text_revision=text.revision)
        db.add(indexed)
    elif fresh:
        await db.execute(delete(Passage).where(Passage.note_ref == indexed.id))
    indexed.provider_id, indexed.service_date = note.provider_id, note.service_date
    indexed.patient_key = patient_key(key, note.patient_name, note.patient_birth_date)
    indexed.text_revision = text.revision
    await db.flush()
    if fresh:
        stated = await _stated_time(db, note)
        await _store(db, indexed, _fingerprinted(key, text.text, name_words(note.patient_name), stated))
    return indexed


async def _stated_time(db: AsyncSession, note: Note) -> StatedTime | None:
    analysis = await db.get(Analysis, note.current_analysis_id) if note.current_analysis_id else None
    return stated_time(analysis.report if analysis is not None else None)


async def prune_passages(db: AsyncSession, today: date) -> int:
    async with exclusive_job(db, PRUNE_LOCK) as held:
        if not held:
            return 0
        stale = await _stale_notes(db, today - timedelta(days=PASSAGE_RETENTION_DAYS))
        for practice_id, note_refs in stale.items():
            await _prune_notes(db, practice_id, note_refs)
        for practice_id in (await db.scalars(select(distinct(PassageCluster.practice_id)))).all():
            await _prune_clusters(db, practice_id)
    return sum(len(note_refs) for note_refs in stale.values())


def _fingerprinted(
    key: FingerprintKey, text: str, drop: frozenset[str], stated: StatedTime | None
) -> list[tuple[TextPassage, Fingerprint]]:
    found = [*note_passages(text, drop), *time_statements(text, stated, drop)]
    return [(passage, fingerprint(key, passage.words)) for passage in found]


async def _store(db: AsyncSession, row: PassageNote, found: list[tuple[TextPassage, Fingerprint]]) -> None:
    candidates = await passage_candidates(db, row, [print_ for _, print_ in found])
    touched: set[int] = set()
    for ordinal, (passage, print_) in enumerate(found):
        matches = [candidate for candidate in candidates if _matches(passage.section, print_, candidate)]
        cluster_id = await _cluster_for(db, row, matches)
        if cluster_id is not None:
            touched.add(cluster_id)
            await _join(db, matches, cluster_id)
        db.add(_passage_row(row.id, ordinal, passage, print_, cluster_id))
    await db.flush()
    await _mark_templates(db, touched)


async def passage_candidates(db: AsyncSession, row: PassageNote, prints: Sequence[Fingerprint]) -> list[Candidate]:
    keys = sorted({band for print_ in prints for band in print_.bands})
    if not keys:
        return []
    wanted = bindparam("band_keys", keys, type_=ARRAY(BigInteger))
    rows = await db.execute(
        select(
            Passage.note_ref,
            Passage.ordinal,
            PassageNote.note_id,
            PassageNote.service_date,
            Passage.section,
            Passage.exact_hash,
            Passage.simhash,
            Passage.cluster_id,
        )
        .join(PassageNote, PassageNote.id == Passage.note_ref)
        .where(BAND_LOOKUP.overlap(wanted), PassageNote.practice_id == row.practice_id, Passage.note_ref != row.id)
        .ext(distinct_on(*SAME_PRINT))
        .order_by(*SAME_PRINT, PassageNote.service_date, Passage.note_ref, Passage.ordinal)
    )
    return [Candidate(*found) for found in rows.all()]


def _matches(section: str, print_: Fingerprint, candidate: Candidate) -> bool:
    timed = section == TIME
    if timed != (candidate.section == TIME):
        return False
    if print_.exact == candidate.exact_hash:
        return True
    return not timed and is_near(print_.simhash, candidate.simhash)


async def _cluster_for(db: AsyncSession, row: PassageNote, matches: list[Candidate]) -> int | None:
    if not matches:
        return None
    earliest = min(matches, key=lambda match: (match.service_date, match.note_ref, match.ordinal))
    clustered = [match.cluster_id for match in matches if match.cluster_id is not None]
    chosen = earliest.cluster_id if earliest.cluster_id is not None else min(clustered, default=None)
    if chosen is not None:
        await db.execute(
            update(PassageCluster)
            .where(PassageCluster.id == chosen, PassageCluster.first_seen > row.service_date)
            .values(first_note_id=row.note_id, first_seen=row.service_date)
        )
        return chosen
    first_note, first_seen = (
        (row.note_id, row.service_date)
        if row.service_date < earliest.service_date
        else (earliest.note_id, earliest.service_date)
    )
    cluster = PassageCluster(practice_id=row.practice_id, first_note_id=first_note, first_seen=first_seen)
    db.add(cluster)
    await db.flush()
    return cluster.id


async def _join(db: AsyncSession, matches: list[Candidate], cluster_id: int) -> None:
    alone = [match for match in matches if match.cluster_id is None]
    if not alone:
        return
    keys = [(match.note_ref, match.ordinal) for match in alone]
    await db.execute(
        update(Passage).where(tuple_(Passage.note_ref, Passage.ordinal).in_(keys)).values(cluster_id=cluster_id)
    )
    for match in alone:
        match.cluster_id = cluster_id


def _passage_row(
    note_ref: int, ordinal: int, passage: TextPassage, print_: Fingerprint, cluster: int | None
) -> Passage:
    band_0, band_1, band_2, band_3 = print_.bands
    return Passage(
        note_ref=note_ref,
        ordinal=ordinal,
        section=passage.section,
        start_offset=passage.start,
        end_offset=passage.end,
        word_count=len(passage.words),
        exact_hash=print_.exact,
        simhash=print_.simhash,
        band_0=band_0,
        band_1=band_1,
        band_2=band_2,
        band_3=band_3,
        cluster_id=cluster,
    )


async def _mark_templates(db: AsyncSession, cluster_ids: set[int]) -> None:
    if not cluster_ids:
        return
    shared = (
        select(Passage.cluster_id)
        .join(PassageNote, PassageNote.id == Passage.note_ref)
        .join(Note, Note.id == PassageNote.note_id)
        .where(Passage.cluster_id.in_(cluster_ids))
        .group_by(Passage.cluster_id, Note.project_id)
        .having(func.count(distinct(PassageNote.provider_id)) >= TEMPLATE_PROVIDERS)
    )
    await db.execute(
        update(PassageCluster)
        .where(PassageCluster.id.in_(shared), PassageCluster.template.is_(False))
        .values(template=True)
    )


async def _stale_notes(db: AsyncSession, cutoff: date) -> dict[str, list[int]]:
    rows = await db.execute(
        select(PassageNote.practice_id, PassageNote.id)
        .join(Note, Note.id == PassageNote.note_id)
        .where(or_(PassageNote.service_date < cutoff, Note.status == VOIDED))
        .order_by(PassageNote.practice_id, PassageNote.id)
    )
    stale: dict[str, list[int]] = {}
    for practice_id, note_ref in rows.all():
        stale.setdefault(practice_id, []).append(note_ref)
    return stale


async def _prune_notes(db: AsyncSession, practice_id: str, note_refs: list[int]) -> None:
    for start in range(0, len(note_refs), PRUNE_BATCH):
        await hold_transaction_lock(db, LOCK_PREFIX + practice_id)
        await db.execute(delete(PassageNote).where(PassageNote.id.in_(note_refs[start : start + PRUNE_BATCH])))
        await db.commit()


async def _prune_clusters(db: AsyncSession, practice_id: str) -> None:
    await hold_transaction_lock(db, LOCK_PREFIX + practice_id)
    used = exists().where(Passage.cluster_id == PassageCluster.id)
    await db.execute(delete(PassageCluster).where(PassageCluster.practice_id == practice_id, ~used))
    await db.commit()
