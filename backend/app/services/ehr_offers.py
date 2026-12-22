from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.adapters.guarded_http import OutboundError
from app.models import Activity, EhrConnection, EhrDocument, EhrPullRun
from app.services.ehr_documents import REFUSED, UNREACHABLE_PARTS, Shelf, take_document
from app.services.ehr_resources import DocumentReference, documents_in

__all__ = ["CURABLE_REASONS", "OFFERED_AGAIN_PER_RUN", "offer_again"]

CURABLE_REASONS = ("no_provider", "no_place", "attachment_unavailable", "upload_refused")
OFFERED_AGAIN_PER_RUN = 50
SETUP_CHANGES = ("provider saved", "providers imported", "intake saved")
FAILURES_BEFORE_STOPPING = 3


async def offer_again(
    shelf: Shelf,
    connection: EhrConnection,
    *,
    wanted: Callable[[DocumentReference], bool],
    spent: Callable[[], bool],
    count: Callable[[str], None],
) -> None:
    failures = 0
    for refused in await _curable(shelf.db, connection):
        if spent() or failures >= FAILURES_BEFORE_STOPPING:
            return
        try:
            count(await _offer(shelf, refused, wanted))
        except OutboundError:
            failures += 1


async def _offer(shelf: Shelf, refused: EhrDocument, wanted: Callable[[DocumentReference], bool]) -> str:
    try:
        resource = await shelf.fhir.read(f"DocumentReference/{refused.document_id}", "DocumentReference")
        document = next(documents_in({"entry": [{"resource": resource}]}), None)
    except UNREACHABLE_PARTS:
        document = None
    if document is not None and document.id == refused.document_id and wanted(document):
        return await take_document(shelf, document)
    shelf.db.add(_still_refused(shelf, refused))
    await shelf.db.commit()
    return REFUSED


def _still_refused(shelf: Shelf, refused: EhrDocument) -> EhrDocument:
    return EhrDocument(
        practice_id=refused.practice_id,
        run_id=shelf.run.id,
        document_id=refused.document_id,
        document_version=refused.document_version,
        encounter_id=refused.encounter_id,
        practitioner_id=refused.practitioner_id,
        outcome=REFUSED,
        reason=refused.reason,
        file_bytes=refused.file_bytes,
    )


async def _curable(db: AsyncSession, connection: EhrConnection) -> list[EhrDocument]:
    later = aliased(EhrDocument)
    recorded_since = exists().where(
        later.practice_id == EhrDocument.practice_id,
        later.document_id == EhrDocument.document_id,
        or_(
            later.created_at > EhrDocument.created_at,
            and_(later.created_at == EhrDocument.created_at, later.id > EhrDocument.id),
        ),
    )
    rows = await db.scalars(
        select(EhrDocument)
        .join(EhrPullRun, EhrPullRun.id == EhrDocument.run_id)
        .join(EhrConnection, EhrConnection.id == EhrPullRun.connection_id)
        .where(
            EhrDocument.practice_id == connection.practice_id,
            EhrDocument.outcome == REFUSED,
            EhrDocument.reason.in_(CURABLE_REASONS),
            EhrConnection.base_url == connection.base_url,
            EhrPullRun.created_at < await _setup_changed_at(db, connection),
            ~recorded_since,
        )
        .order_by(EhrPullRun.created_at, EhrDocument.created_at, EhrDocument.id)
        .limit(OFFERED_AGAIN_PER_RUN)
    )
    return list(rows.all())


async def _setup_changed_at(db: AsyncSession, connection: EhrConnection) -> datetime:
    saved = await db.scalar(
        select(func.max(Activity.created_at)).where(
            Activity.practice_id == connection.practice_id, Activity.action.in_(SETUP_CHANGES)
        )
    )
    return max(saved, connection.created_at) if saved is not None else connection.created_at
