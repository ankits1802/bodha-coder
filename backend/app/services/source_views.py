from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.calendar import today_in
from app.core.deps import Actor
from app.models import SourceFile, SourceNote, SourcePart
from app.services.source_boundaries import ProposedNote, proposed_split
from app.services.source_files import open_sources, source_for
from app.services.source_notes import part_name
from app.services.source_reads import latest_readings
from app.services.source_splits import current_split, split_parts

__all__ = ["source_detail", "source_rows"]


async def source_rows(db: AsyncSession, actor: Actor, *, project_id: str | None) -> list[dict[str, Any]]:
    return [
        source_row(source) | {"notes": len(await _proposed_notes(db, actor, source))}
        for source in await open_sources(db, actor, project_id=project_id)
    ]


def source_row(source: SourceFile) -> dict[str, Any]:
    return {
        "id": source.id,
        "file_name": source.file_name,
        "channel": source.channel,
        "project_id": source.project_id,
        "pages": source.pages,
        "state": source.state,
        "error": source.error,
        "created_at": source.created_at.isoformat(),
    }


async def source_detail(db: AsyncSession, actor: Actor, source_id: str) -> dict[str, Any]:
    source = await source_for(db, actor, source_id)
    split = await current_split(db, source.id)
    parts = await split_parts(db, split.id) if split else []
    proposed = await _proposed_notes(db, actor, source)
    used = {page for note in proposed for page in note.pages}
    return source_row(source) | {
        "notes": len(proposed),
        "revision": split.revision if split else 0,
        "proposed": [_note_view(note) for note in proposed],
        "left_out": [page for page in range(1, source.pages + 1) if page not in used] if proposed else [],
        "chosen": split.notes if split else [],
        "parts": _part_views(source, parts, await _outcomes(db, parts)),
    }


async def _proposed_notes(db: AsyncSession, actor: Actor, source: SourceFile) -> tuple[ProposedNote, ...]:
    readings = await latest_readings(db, source.id)
    return proposed_split(readings, today=today_in(actor.zone)).notes if readings else ()


async def _outcomes(db: AsyncSession, parts: Sequence[SourcePart]) -> dict[str, SourceNote]:
    rows = await db.scalars(select(SourceNote).where(SourceNote.part_id.in_([part.id for part in parts])))
    return {row.part_id: row for row in rows.all()}


def _note_view(note: ProposedNote) -> dict[str, Any]:
    return {
        "pages": list(note.pages),
        "patient": note.patient,
        "birth_date": note.birth_date.isoformat() if note.birth_date else None,
        "service_date": note.service_date.isoformat() if note.service_date else None,
        "provider": note.provider,
        "problems": list(note.problems),
    }


def _part_views(
    source: SourceFile, parts: Sequence[SourcePart], outcomes: Mapping[str, SourceNote]
) -> list[dict[str, Any]]:
    notes = [part for part in parts if part.kind == "note"]
    return [
        {
            "id": part.id,
            "name": part_name(source, part, len(notes)),
            "pages": part.pages,
            "outcome": outcomes[part.id].outcome if part.id in outcomes else None,
            "note_id": outcomes[part.id].note_id if part.id in outcomes else None,
        }
        for part in notes
    ]
