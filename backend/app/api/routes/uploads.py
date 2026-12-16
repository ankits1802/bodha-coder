from __future__ import annotations

from dataclasses import asdict
from datetime import date
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from pydantic import BaseModel, Field, TypeAdapter, ValidationError

from app.api.bodies import RenameBatchBody, VoidBatchBody
from app.api.responses.base import ExactRoute
from app.api.responses.uploads import (
    BatchPage,
    BatchVoidPreview,
    FilePreview,
    PickerSetup,
    UploadLimits,
    UploadResult,
    VoidedBatch,
)
from app.api.responses.work import BatchRef
from app.api.wiring import Fields, Pages, RequestDeadline, Store
from app.codes.em import VISIT_RULES_FROM
from app.codes.icd import served_through
from app.codes.service_dates import first_readable_date
from app.core.calendar import today_in
from app.core.config import MEGABYTE, UPLOAD_REQUEST_FILES, UPLOAD_REQUEST_MB, get_settings
from app.core.deps import Actor, Db, require
from app.core.errors import Invalid
from app.core.roles import ADMINS, UPLOADERS
from app.services import (
    audit_projects,
    audit_uploads,
    batch_progress,
    batch_voids,
    upload_preview,
    upload_results,
    upload_runs,
    uploads,
)
from app.services.batch_voids import RUN_KEY, UPLOAD_KEY, BatchKey
from app.services.drive_connections import lasting_picker
from app.services.file_reads import FileReading

router = APIRouter(tags=["uploads"], route_class=ExactRoute)
Uploader = Annotated[Actor, Depends(require(*UPLOADERS))]
Admin = Annotated[Actor, Depends(require(*ADMINS))]
DEFAULT_FILE_NAME = "document.pdf"
REQUEST_BYTES = UPLOAD_REQUEST_MB * MEGABYTE


class FileDetail(BaseModel):
    billed: str | None = Field(default=None, max_length=500)
    visit_type: str | None = Field(default=None, max_length=40)
    provider_id: str | None = Field(default=None, max_length=36)
    service_date: date | None = None
    place_code: str | None = Field(default=None, max_length=2)
    payer: str | None = Field(default=None, max_length=64)
    upload_anyway: bool = False

    def placement(self) -> uploads.FilePlacement:
        return uploads.FilePlacement(self.provider_id, self.service_date, self.place_code)

    def payer_choice(self, batch: str | None) -> str | None:
        if "payer" in self.model_fields_set:
            return self.payer or uploads.NO_PAYER
        return batch


DETAILS = TypeAdapter(list[FileDetail])


@router.get("/uploads/limits", response_model=UploadLimits)
async def limits(actor: Uploader) -> dict[str, int | str]:
    return {
        "max_file_mb": get_settings().max_upload_mb,
        "code_sets_from": first_readable_date().isoformat(),
        "code_sets_through": served_through().isoformat(),
        "visit_rules_from": VISIT_RULES_FROM.isoformat(),
    }


@router.get("/config/picker", response_model=PickerSetup)
async def picker_config(actor: Uploader) -> dict[str, dict[str, str] | None]:
    picker = lasting_picker()
    return {"picker": asdict(picker) if picker else None}


@router.post(
    "/uploads/preview",
    response_model=list[FilePreview],
    form_limits={"max_files": UPLOAD_REQUEST_FILES},
    max_body_size=REQUEST_BYTES,
)
async def preview(
    db: Db,
    actor: Uploader,
    *,
    deadline: RequestDeadline,
    reader: Pages,
    fields: Fields,
    files: Annotated[list[UploadFile], File()],
    project_id: Annotated[str | None, Form(max_length=36)] = None,
) -> list[dict[str, Any]]:
    if project_id is not None:
        project_id = (await audit_projects.open_project(db, actor, project_id)).id
    chosen = [upload_preview.PreviewFile(file.filename or DEFAULT_FILE_NAME, await file.read()) for file in files]
    readers = upload_preview.Readers(deadline, reader, fields)
    return await upload_preview.preview_files(db, actor, chosen, readers, project_id=project_id)


@router.post(
    "/uploads",
    response_model=UploadResult,
    form_limits={"max_files": UPLOAD_REQUEST_FILES},
    max_body_size=REQUEST_BYTES,
)
async def upload(
    *,
    db: Db,
    store: Store,
    actor: Uploader,
    deadline: RequestDeadline,
    fields: Fields,
    visit_type: Annotated[str, Form(max_length=40)],
    details: Annotated[str, Form()],
    files: Annotated[list[UploadFile], File()],
    provider_id: Annotated[str | None, Form()] = None,
    service_date: Annotated[date | None, Form()] = None,
    place_code: Annotated[str | None, Form(max_length=2)] = None,
    payer: Annotated[str | None, Form(max_length=64)] = None,
    upload_run: Annotated[UUID | None, Form()] = None,
    project_id: Annotated[str | None, Form(max_length=36)] = None,
) -> dict[str, Any]:
    chosen = await _chosen_files(files, details, payer)
    default = uploads.FilePlacement(provider_id, service_date, place_code)
    run = str(upload_run) if upload_run else None
    reading = FileReading(fields, deadline)
    if project_id is not None:
        request = audit_uploads.ProjectUploadRequest(project_id, chosen, default, visit_type, run, reading)
        found = await audit_uploads.upload_into_project(db, store, actor, request)
        return _result_view(found.result, found.outside_codes)
    planned = uploads.grouped_files(chosen, default, visit_type, today=today_in(actor.zone))
    return _result_view(await uploads.create_upload(db, store, actor, planned, run=run, reading=reading), [])


def _result_view(result: upload_results.UploadResult, outside_codes: list[str]) -> dict[str, Any]:
    return {
        "batch_id": result.batch_id,
        "batch_ids": result.batch_ids,
        "run_id": result.run_id,
        "accepted": result.sent,
        "duplicates": result.duplicates,
        "same_visits": result.same_visits,
        "outside_codes": outside_codes,
    }


async def _chosen_files(
    files: list[UploadFile], details: str, payer: str | None
) -> list[tuple[uploads.UploadFile, uploads.FilePlacement]]:
    try:
        parsed = DETAILS.validate_json(details)
    except ValidationError as error:
        raise Invalid("file details are not valid") from error
    if len(parsed) != len(files):
        raise Invalid("send one detail entry per file")
    return [
        (
            uploads.UploadFile(
                file.filename or DEFAULT_FILE_NAME,
                await file.read(),
                detail.billed,
                detail.visit_type,
                detail.payer_choice(payer),
                upload_anyway=detail.upload_anyway,
            ),
            detail.placement(),
        )
        for file, detail in zip(files, parsed, strict=True)
    ]


@router.get("/batches", response_model=BatchPage)
async def batches(db: Db, actor: Uploader, offset: Annotated[int, Query(ge=0)] = 0) -> dict[str, Any]:
    return await batch_progress.batch_history(db, actor.practice_id, offset=offset)


@router.patch("/batches/{batch_id}", response_model=BatchRef)
async def rename_batch(batch_id: str, body: RenameBatchBody, db: Db, actor: Uploader) -> dict[str, str]:
    run = await upload_runs.rename_run(db, actor, batch_id, body.name)
    return {"id": run.id, "name": upload_runs.batch_name(run, None, actor.zone)}


@router.post("/batches/{batch_id}/void", response_model=VoidedBatch)
async def void_batch(batch_id: str, body: VoidBatchBody, db: Db, actor: Admin) -> dict[str, Any]:
    return asdict(await batch_voids.void_batch(db, actor, BatchKey(UPLOAD_KEY, batch_id), body.reason))


@router.get("/batches/{batch_id}/void-preview", response_model=BatchVoidPreview)
async def batch_void_preview(batch_id: str, db: Db, actor: Admin) -> dict[str, Any]:
    return asdict(await batch_voids.void_preview(db, actor, BatchKey(UPLOAD_KEY, batch_id)))


@router.post("/upload-runs/{run_id}/void", response_model=VoidedBatch)
async def void_run(run_id: str, body: VoidBatchBody, db: Db, actor: Admin) -> dict[str, Any]:
    return asdict(await batch_voids.void_batch(db, actor, BatchKey(RUN_KEY, run_id), body.reason))


@router.get("/upload-runs/{run_id}/void-preview", response_model=BatchVoidPreview)
async def run_void_preview(run_id: str, db: Db, actor: Admin) -> dict[str, Any]:
    return asdict(await batch_voids.void_preview(db, actor, BatchKey(RUN_KEY, run_id)))
