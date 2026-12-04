from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from itertools import combinations
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.passages import TIME
from app.models import Passage, PassageCluster, PassageNote

__all__ = ["SIMILARITY_DECIMALS", "NotePassages", "cloned_pairs", "note_passage_words"]

SIMILARITY_DECIMALS = 3


@dataclass(frozen=True)
class NotePassages:
    words: int
    clusters: Mapping[int, int] = field(default_factory=dict)


def cloned_pairs(notes: Mapping[str, NotePassages]) -> tuple[int, list[dict[str, Any]]]:
    order = {note_id: index for index, note_id in enumerate(notes)}
    sharing: dict[int, list[str]] = {}
    for note_id, passages in notes.items():
        for cluster_id in passages.clusters:
            sharing.setdefault(cluster_id, []).append(note_id)
    paired = {pair for members in sharing.values() for pair in combinations(members, 2)}
    pairs = [_pair(notes, first, second) for first, second in sorted(paired, key=lambda pair: _rank(order, pair))]
    return sum(1 for passages in notes.values() if passages.words > 0), pairs


async def note_passage_words(db: AsyncSession, note_ids: Sequence[str]) -> dict[str, NotePassages]:
    if not note_ids:
        return {}
    rows = await db.execute(
        select(
            PassageNote.note_id,
            Passage.cluster_id,
            Passage.word_count,
            PassageCluster.template,
            PassageCluster.approved_at,
        )
        .join(Passage, Passage.note_ref == PassageNote.id)
        .outerjoin(PassageCluster, PassageCluster.id == Passage.cluster_id)
        .where(PassageNote.note_id.in_(note_ids), Passage.section != TIME)
    )
    words: dict[str, int] = {}
    clusters: dict[str, dict[int, int]] = {}
    for note_id, cluster_id, count, template, approved_at in rows.all():
        words[note_id] = words.get(note_id, 0) + count
        shared = clusters.setdefault(note_id, {})
        if cluster_id is not None and not template and approved_at is None:
            shared[cluster_id] = shared.get(cluster_id, 0) + count
    return {note_id: NotePassages(words[note_id], clusters[note_id]) for note_id in note_ids if note_id in words}


def _pair(notes: Mapping[str, NotePassages], first: str, second: str) -> dict[str, Any]:
    one, other = notes[first], notes[second]
    common = one.clusters.keys() & other.clusters.keys()
    shared = sum(one.clusters[cluster] + other.clusters[cluster] for cluster in common)
    similarity = shared / (one.words + other.words)
    return {"first": first, "second": second, "similarity": round(similarity, SIMILARITY_DECIMALS)}


def _rank(order: Mapping[str, int], pair: tuple[str, str]) -> tuple[int, int]:
    return order[pair[0]], order[pair[1]]
