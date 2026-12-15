from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import VOIDED, Batch, Note, Provider, User
from app.models.upload_runs import UploadRun
from app.services.upload_runs import run_of_batch
from app.services.uploads import FHIR_SOURCE, INTAKE_SOURCE

__all__ = ["HISTORY_PAGE", "TODAY_BATCHES", "UPLOADER_LABELS", "batch_history", "recent_batches", "status_counts"]

HISTORY_PAGE = 50
TODAY_BATCHES = 6
UPLOADER_LABELS = {INTAKE_SOURCE: "Intake", FHIR_SOURCE: "EHR"}
LIVE_NOTE = exists().where(Note.batch_id == Batch.id, Note.status != VOIDED)


async def batch_history(db: AsyncSession, practice_id: str, *, offset: int) -> dict[str, Any]:
    filters = (Batch.practice_id == practice_id, LIVE_NOTE)
    rows = (
        await db.execute(
            select(Batch, Provider.name, User.name, UploadRun.project_id)
            .join(Provider, Provider.id == Batch.provider_id)
            .outerjoin(User, User.id == Batch.created_by)
            .outerjoin(UploadRun, run_of_batch())
            .where(*filters)
            .order_by(Batch.created_at.desc(), Batch.id)
            .offset(offset)
            .limit(HISTORY_PAGE)
        )
    ).all()
    counts = await status_counts(db, [batch.id for batch, *_ in rows])
    return {
        "items": [
            _history_row(batch, provider, uploader, counts.get(batch.id, {}), project_id=project_id)
            for batch, provider, uploader, project_id in rows
        ],
        "total": await db.scalar(select(func.count()).select_from(Batch).where(*filters)) or 0,
        "offset": offset,
        "page_size": HISTORY_PAGE,
    }


async def recent_batches(db: AsyncSession, practice_id: str, *, since: datetime) -> dict[str, Any]:
    recent = (Batch.practice_id == practice_id, Batch.created_at >= since)
    rows = (
        await db.execute(
            select(Batch, Provider.name, UploadRun.project_id)
            .join(Provider, Provider.id == Batch.provider_id)
            .outerjoin(UploadRun, run_of_batch())
            .where(*recent, LIVE_NOTE)
            .order_by(Batch.created_at.desc(), Batch.id)
            .limit(TODAY_BATCHES)
        )
    ).all()
    shown = [batch.id for batch, *_ in rows]
    counts = await status_counts(db, shown)
    return {
        "batches": [
            _progress_row(batch, provider, counts.get(batch.id, {}), project_id=project_id)
            for batch, provider, project_id in rows
        ],
        "more_batches": await _more_batches(db, (*recent, Batch.id.not_in(shown))),
    }


async def status_counts(db: AsyncSession, batch_ids: list[str]) -> dict[str, dict[str, int]]:
    if not batch_ids:
        return {}
    rows = await db.execute(
        select(Note.batch_id, Note.status, func.count())
        .where(Note.batch_id.in_(batch_ids), Note.status != VOIDED)
        .group_by(Note.batch_id, Note.status)
    )
    found: dict[str, dict[str, int]] = {}
    for batch_id, status, count in rows:
        found.setdefault(batch_id, {})[status] = count
    return found


async def _more_batches(db: AsyncSession, rest: Sequence[ColumnElement[bool]]) -> dict[str, Any] | None:
    batches = await db.scalar(select(func.count()).select_from(Batch).where(*rest, LIVE_NOTE)) or 0
    if batches == 0:
        return None
    rows = await db.execute(
        select(Note.status, func.count())
        .join(Batch, Batch.id == Note.batch_id)
        .where(*rest, Note.status != VOIDED)
        .group_by(Note.status)
    )
    return {"batches": batches, "counts": dict(rows.tuples().all())}


def _uploader_label(batch: Batch, user_name: str | None) -> str:
    return UPLOADER_LABELS.get(batch.source) or user_name or ""


def _progress_row(batch: Batch, provider: str, counts: dict[str, int], *, project_id: str | None) -> dict[str, Any]:
    return {
        "id": batch.id,
        "run_id": batch.upload_run,
        "project_id": project_id,
        "provider_name": provider,
        "service_date": batch.service_date.isoformat(),
        "place_code": batch.place_code,
        "counts": counts,
    }


def _history_row(
    batch: Batch, provider: str, uploader: str | None, counts: dict[str, int], *, project_id: str | None
) -> dict[str, Any]:
    return {
        **_progress_row(batch, provider, counts, project_id=project_id),
        "visit_type": batch.visit_type,
        "uploaded_by": _uploader_label(batch, uploader),
        "created_at": batch.created_at.isoformat(),
    }
