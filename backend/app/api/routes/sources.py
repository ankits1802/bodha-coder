from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile

from app.api.body_limits import FILE_REQUEST_BYTES, ONE_FILE_FORM
from app.api.responses.base import ExactRoute, file_download, inline_file
from app.api.responses.sources import SourceDetail, SourceRow
from app.api.responses.uploads import FilePreview, UploadResult
from app.api.routes.uploads import DEFAULT_FILE_NAME, upload_result_view
from app.api.source_bodies import KeepWholeBody, PartIdsBody, PlacePartsBody, SplitBody
from app.api.wiring import Fields, Pages, RequestDeadline, Store
from app.core.deps import Actor, Db, require
from app.core.roles import UPLOADERS
from app.services import source_files, source_notes, source_splits, source_views, upload_preview
from app.services.file_reads import FileReading
from app.services.note_files import PDF_TYPE

router = APIRouter(prefix="/sources", tags=["uploads"], route_class=ExactRoute)
Uploader = Annotated[Actor, Depends(require(*UPLOADERS))]


@router.post("", response_model=SourceDetail, form_limits=ONE_FILE_FORM, max_body_size=FILE_REQUEST_BYTES)
async def hold(
    db: Db,
    store: Store,
    actor: Uploader,
    *,
    file: Annotated[UploadFile, File()],
    project_id: Annotated[str | None, Form(max_length=36)] = None,
) -> dict[str, Any]:
    sent = source_files.SentSource(file.filename or DEFAULT_FILE_NAME, await file.read(), project_id)
    source = await source_files.hold_source(db, store, actor, sent)
    return await source_views.source_detail(db, actor, source.id)


@router.get("", response_model=list[SourceRow])
async def listed(
    db: Db, actor: Uploader, project_id: Annotated[str | None, Query(max_length=36)] = None
) -> list[dict[str, Any]]:
    return await source_views.listed_sources(db, actor, project_id=project_id)


@router.get("/{source_id}", response_model=SourceDetail)
async def detail(source_id: str, db: Db, actor: Uploader) -> dict[str, Any]:
    return await source_views.opened_source(db, actor, source_id)


@router.get("/{source_id}/document", **file_download(PDF_TYPE))
async def document(source_id: str, db: Db, actor: Uploader, store: Store) -> Response:
    data = await source_files.original_file(db, store, actor, source_id)
    return inline_file(data, PDF_TYPE, f"bodha-file-{source_id[:8]}.pdf")


@router.post("/{source_id}/split", response_model=SourceDetail)
async def split(source_id: str, body: SplitBody, db: Db, actor: Uploader) -> dict[str, Any]:
    await source_splits.confirm_split(db, actor, source_id, body.notes, revision=body.revision)
    return await source_views.source_detail(db, actor, source_id)


@router.post("/{source_id}/whole", response_model=SourceDetail)
async def whole(source_id: str, body: KeepWholeBody, db: Db, actor: Uploader) -> dict[str, Any]:
    await source_splits.keep_whole(db, actor, source_id, revision=body.revision)
    return await source_views.source_detail(db, actor, source_id)


@router.post("/{source_id}/remove", status_code=204)
async def remove(source_id: str, db: Db, actor: Uploader) -> None:
    await source_files.remove_source(db, actor, source_id)


@router.post("/{source_id}/preview", response_model=list[FilePreview])
async def preview(
    source_id: str,
    body: PartIdsBody,
    db: Db,
    actor: Uploader,
    *,
    store: Store,
    deadline: RequestDeadline,
    reader: Pages,
    fields: Fields,
) -> list[dict[str, Any]]:
    source = await source_files.source_for(db, actor, source_id)
    files = await source_notes.part_files(db, store, actor, source_id, body.part_ids)
    readers = upload_preview.Readers(deadline, reader, fields)
    return await upload_preview.preview_files(db, actor, files, readers, project_id=source.project_id)


@router.post("/{source_id}/notes", response_model=UploadResult)
async def notes(
    source_id: str,
    body: PlacePartsBody,
    db: Db,
    actor: Uploader,
    *,
    store: Store,
    deadline: RequestDeadline,
    fields: Fields,
) -> dict[str, Any]:
    run = str(body.upload_run) if body.upload_run else None
    parts = [part.placed() for part in body.parts]
    sent = source_notes.SourceUpload(parts, body.visit_type, run, FileReading(fields, deadline))
    found = await source_notes.place_parts(db, store, actor, source_id, sent)
    return upload_result_view(found.result, found.outside_codes)
