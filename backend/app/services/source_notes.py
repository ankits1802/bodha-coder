from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from itertools import groupby

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.object_store import ObjectStore
from app.core.calendar import today_in
from app.core.config import UPLOAD_REQUEST_FILES
from app.core.deps import Actor
from app.core.errors import Conflict, Invalid, NotFound
from app.models import SourceFile, SourceNote, SourcePart, new_id
from app.models.quality import AuditProject
from app.services.audit_uploads import ProjectUpload, ProjectUploadRequest, upload_into_project
from app.services.file_reads import FileReading, stored_answer
from app.services.held_files import holder_of
from app.services.same_visits import Visit, same_day_notes
from app.services.source_files import source_for
from app.services.source_splits import current_split, split_parts
from app.services.upload_matching import seen_patient
from app.services.upload_preview import PreviewFile
from app.services.upload_results import UploadResult, combined_results
from app.services.uploads import FilePlacement, UploadFile, create_upload, grouped_files

__all__ = ["LEAVE_OUT_REASONS", "PlacedPart", "SourceUpload", "note_parts", "part_files", "part_name", "place_parts"]

LEAVE_OUT_REASONS = ("already_uploaded", "same_visit", "not_this_provider", "outside_codes", "removed")
NOT_PLACING = "this file is not split yet"
NOT_ITS_PART = "note not found in this file"
TOO_MANY = f"add at most {UPLOAD_REQUEST_FILES} notes at a time"
ONE_OUTCOME = "uq_source_notes_part"
ChosenFile = tuple[UploadFile, FilePlacement]
Outcome = tuple[str, str | None]


@dataclass(frozen=True)
class PlacedPart:
    part_id: str
    placement: FilePlacement
    billed: str | None = None
    visit_type: str | None = None
    payer: str | None = None
    upload_anyway: bool = False
    leave_out: str | None = None


@dataclass(frozen=True)
class SourceUpload:
    parts: Sequence[PlacedPart]
    visit_type: str
    run: str | None
    reading: FileReading


@dataclass(frozen=True)
class _Placing:
    store: ObjectStore
    actor: Actor
    source: SourceFile
    sent: SourceUpload
    named: Mapping[str, SourcePart]


def part_name(source: SourceFile, part: SourcePart, count: int) -> str:
    if len(part.pages) == source.pages:
        return f"{source.file_name.rsplit('.', 1)[0]}.pdf"
    return f"Note {part.position} of {count}, {_page_words(part.pages)}.pdf"


def _page_words(pages: Sequence[int]) -> str:
    runs = [[page for _, page in run] for _, run in groupby(enumerate(sorted(pages)), lambda item: item[1] - item[0])]
    words = ", ".join(str(run[0]) if len(run) == 1 else f"{run[0]}-{run[-1]}" for run in runs)
    return f"{'page' if len(pages) == 1 else 'pages'} {words}"


async def note_parts(db: AsyncSession, source: SourceFile) -> list[SourcePart]:
    split = await current_split(db, source.id)
    return [part for part in await split_parts(db, split.id) if part.kind == "note"] if split else []


async def part_files(
    db: AsyncSession, store: ObjectStore, actor: Actor, source_id: str, part_ids: Collection[str]
) -> list[PreviewFile]:
    source = await source_for(db, actor, source_id)
    parts, count = await _chosen_parts(db, source, part_ids)
    await db.commit()
    return [PreviewFile(part_name(source, part, count), await store.get(str(part.file_key))) for part in parts]


async def _chosen_parts(
    db: AsyncSession, source: SourceFile, part_ids: Collection[str]
) -> tuple[list[SourcePart], int]:
    if source.state != "placing":
        raise Conflict(NOT_PLACING)
    if len(part_ids) > UPLOAD_REQUEST_FILES:
        raise Invalid(TOO_MANY)
    known = {part.id: part for part in await note_parts(db, source)}
    if not part_ids or not set(part_ids) <= set(known):
        raise NotFound(NOT_ITS_PART)
    return [known[part_id] for part_id in part_ids], len(known)


async def place_parts(
    db: AsyncSession, store: ObjectStore, actor: Actor, source_id: str, sent: SourceUpload
) -> ProjectUpload:
    source = await source_for(db, actor, source_id)
    asked = {part.part_id: part for part in sent.parts}
    parts, count = await _chosen_parts(db, source, list(asked))
    placing = _Placing(store, actor, source, sent, {part_name(source, part, count): part for part in parts})
    left = {part_id: (part.leave_out, None) for part_id, part in asked.items() if part.leave_out is not None}
    await _record_outcomes(db, source, left)
    added = [(name, part) for name, part in placing.named.items() if part.id not in left]
    found = ProjectUpload(UploadResult([], [], []))
    if added:
        files = [await _upload_file(store, name, part, asked[part.id]) for name, part in added]
        found = await _with_siblings(db, placing, files, await _uploaded(db, placing, files))
    await _settle(db, source_id)
    return found


async def _with_siblings(
    db: AsyncSession, placing: _Placing, files: list[ChosenFile], found: ProjectUpload
) -> ProjectUpload:
    waiting = [chosen for chosen in files if chosen[0].name in found.result.same_visits]
    again = await _beside_siblings(db, placing, waiting) if waiting else []
    if not again:
        return found
    sent = replace(placing.sent, run=found.result.run_id or placing.sent.run)
    return _joined(found, await _uploaded(db, replace(placing, sent=sent), again))


async def _upload_file(store: ObjectStore, name: str, part: SourcePart, asked: PlacedPart) -> ChosenFile:
    data = await store.get(str(part.file_key))
    file = UploadFile(name, data, asked.billed, asked.visit_type, asked.payer, upload_anyway=asked.upload_anyway)
    return file, asked.placement


async def _uploaded(db: AsyncSession, placing: _Placing, files: list[ChosenFile]) -> ProjectUpload:
    source, sent, nothing = placing.source, placing.sent, FilePlacement()
    if source.project_id is not None:
        request = ProjectUploadRequest(source.project_id, files, nothing, sent.visit_type, sent.run, sent.reading)
        found = await upload_into_project(db, placing.store, placing.actor, request)
    else:
        planned = grouped_files(files, nothing, sent.visit_type, today=today_in(placing.actor.zone))
        result = await create_upload(db, placing.store, placing.actor, planned, run=sent.run, reading=sent.reading)
        found = ProjectUpload(result)
    await _record_outcomes(db, source, await _outcomes(db, placing, found))
    return found


async def _outcomes(db: AsyncSession, placing: _Placing, found: ProjectUpload) -> dict[str, Outcome]:
    source, named = placing.source, placing.named
    outcomes: dict[str, Outcome] = {named[name].id: ("outside_codes", None) for name in found.outside_codes}
    for outcome, names in (("note", found.result.sent), ("already_uploaded", found.result.duplicates)):
        for name in names:
            sha256 = str(named[name].sha256)
            holder = await holder_of(db, source.practice_id, sha256, project_id=source.project_id)
            outcomes[named[name].id] = (outcome, holder)
    return outcomes


async def _beside_siblings(db: AsyncSession, placing: _Placing, waiting: Sequence[ChosenFile]) -> list[ChosenFile]:
    siblings = await _notes_of(db, placing.source)
    visits = [await _visit(db, placing, placing.named[file.name], placement) for file, placement in waiting]
    held = await same_day_notes(db, placing.source.practice_id, visits)
    return [
        (replace(file, upload_anyway=True), placement)
        for (file, placement), visit, rows in zip(waiting, visits, held, strict=True)
        if {row.id for row in rows if row.provider_id == visit.provider_id} <= siblings
    ]


async def _visit(db: AsyncSession, placing: _Placing, part: SourcePart, placement: FilePlacement) -> Visit:
    source = placing.source
    provider_id = placement.provider_id
    if source.project_id is not None:
        provider_id = (await db.get_one(AuditProject, source.project_id)).provider_id
    answer = await stored_answer(db, source.practice_id, str(part.sha256))
    seen = seen_patient(answer, on=today_in(placing.actor.zone))
    return Visit(provider_id, placement.service_date, seen.name, seen.birth_date, source.project_id)


async def _notes_of(db: AsyncSession, source: SourceFile) -> set[str]:
    parts = [part.id for part in await note_parts(db, source)]
    rows = await db.scalars(
        select(SourceNote.note_id).where(SourceNote.part_id.in_(parts), SourceNote.outcome == "note")
    )
    return {note_id for note_id in rows.all() if note_id}


async def _record_outcomes(db: AsyncSession, source: SourceFile, outcomes: Mapping[str, Outcome]) -> None:
    if not outcomes:
        return
    rows = [
        {"id": new_id(), "practice_id": source.practice_id, "part_id": part_id, "outcome": outcome, "note_id": note_id}
        for part_id, (outcome, note_id) in outcomes.items()
    ]
    await db.execute(insert(SourceNote).values(rows).on_conflict_do_nothing(constraint=ONE_OUTCOME))
    await db.commit()


async def _settle(db: AsyncSession, source_id: str) -> None:
    source = await db.get_one(SourceFile, source_id, with_for_update=True, populate_existing=True)
    parts = {part.id for part in await note_parts(db, source)}
    placed = await db.scalars(select(SourceNote.part_id).where(SourceNote.part_id.in_(sorted(parts))))
    if source.state == "placing" and parts <= set(placed.all()):
        source.state = "split"
    await db.commit()


def _joined(first: ProjectUpload, second: ProjectUpload) -> ProjectUpload:
    result = combined_results([replace(first.result, same_visits=[]), second.result])
    done = {*second.result.sent, *second.result.duplicates, *second.result.same_visits}
    kept = [name for name in first.result.same_visits if name not in done]
    joined = replace(result, same_visits=[*kept, *result.same_visits], run_id=second.result.run_id)
    return ProjectUpload(joined, [*first.outside_codes, *second.outside_codes])
