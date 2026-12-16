from __future__ import annotations

from dataclasses import dataclass, field, replace

from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.object_store import ObjectStore
from app.core.calendar import today_in
from app.core.deps import Actor
from app.core.errors import Invalid
from app.models.quality import AuditProject
from app.services.audit_projects import may_be_in_scope, open_project
from app.services.file_reads import FileReading
from app.services.upload_results import UploadResult
from app.services.uploads import FilePlacement, UploadFile, billed_codes_for, create_upload, grouped_files

__all__ = ["OTHER_PROVIDER", "ProjectUpload", "ProjectUploadRequest", "upload_into_project"]

OTHER_PROVIDER = "the notes of this project are its provider's"
ChosenFile = tuple[UploadFile, FilePlacement]


@dataclass(frozen=True)
class ProjectUploadRequest:
    project_id: str
    files: list[ChosenFile]
    default: FilePlacement
    visit_type: str
    run: str | None
    reading: FileReading


@dataclass(frozen=True)
class ProjectUpload:
    result: UploadResult
    outside_codes: list[str] = field(default_factory=list)


async def upload_into_project(
    db: AsyncSession, store: ObjectStore, actor: Actor, chosen: ProjectUploadRequest
) -> ProjectUpload:
    project = await open_project(db, actor, chosen.project_id)
    if chosen.default.provider_id not in (None, project.provider_id):
        raise Invalid(OTHER_PROVIDER)
    placed = [(file, _placed(project, file, placement)) for file, placement in chosen.files]
    kept = [(file, placement) for file, placement in placed if may_be_in_scope(project, billed_codes_for(file))]
    outside = [file.name for file, _ in placed if all(file is not item for item, _ in kept)]
    if not kept:
        return ProjectUpload(UploadResult([], [], []), outside)
    default = replace(chosen.default, provider_id=project.provider_id)
    planned = grouped_files(kept, default, chosen.visit_type, today=today_in(actor.zone))
    result = await create_upload(
        db, store, actor, planned, run=chosen.run, project_id=project.id, reading=chosen.reading
    )
    return ProjectUpload(result, outside)


def _placed(project: AuditProject, file: UploadFile, placement: FilePlacement) -> FilePlacement:
    if placement.provider_id not in (None, project.provider_id):
        raise Invalid(f"{file.name}: {OTHER_PROVIDER}")
    return replace(placement, provider_id=project.provider_id)
