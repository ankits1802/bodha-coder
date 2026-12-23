from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.sftp import FileLink, SftpTarget
from app.core.deps import Actor
from app.models import ClaimDelivery, ClaimSubmission, ClaimSubmissionItem, Note, utcnow
from app.services.audit_log import record_access
from app.services.claim_exports import mark_exported
from app.services.claim_status import claim_states

__all__ = [
    "CLAIMS_SENT",
    "OutboundFolder",
    "claim_file_name",
    "record_delivery",
    "settle_unconfirmed",
    "submission_detail",
]

CLAIMS_SENT = "sent claims to the clearinghouse"
BY_SFTP = "sftp"


@dataclass(frozen=True)
class OutboundFolder:
    target: SftpTarget
    path: str


async def settle_unconfirmed(
    db: AsyncSession, actor: Actor, link: FileLink, folder: OutboundFolder, note_ids: Sequence[str] | None
) -> None:
    unconfirmed = await _unconfirmed(db, actor.practice_id, note_ids)
    if not unconfirmed:
        return
    await db.commit()
    async with link.inbox(folder.target, folder.path) as outbound:
        there = {(file.name, file.size) for file in await outbound.listing()}
    for submission, notes in unconfirmed:
        remote = claim_file_name(submission)
        if (remote, submission.file_bytes) not in there:
            continue
        record_delivery(db, actor, submission, "delivered", remote=remote)
        await mark_exported(db, notes)
        record_access(db, actor, CLAIMS_SENT, detail=submission_detail(submission), seen=notes)
    await db.commit()


async def _unconfirmed(
    db: AsyncSession, practice_id: str, note_ids: Sequence[str] | None
) -> list[tuple[ClaimSubmission, list[str]]]:
    settled = select(ClaimDelivery.submission_id).where(ClaimDelivery.practice_id == practice_id)
    query = (
        select(ClaimSubmission, Note.id)
        .join(ClaimSubmissionItem, ClaimSubmissionItem.submission_id == ClaimSubmission.id)
        .join(Note, Note.id == ClaimSubmissionItem.note_id)
        .where(
            ClaimSubmission.practice_id == practice_id,
            ClaimSubmission.delivery == BY_SFTP,
            ClaimSubmission.id.not_in(settled),
            Note.status == "approved",
            Note.exported_at.is_(None),
        )
        .order_by(ClaimSubmission.created_at, Note.id)
    )
    rows = (await db.execute(query)).tuples().all()
    states = await claim_states(db, [note_id for _, note_id in rows], utcnow())
    files: dict[str, tuple[ClaimSubmission, list[str]]] = {}
    for submission, note_id in rows:
        state = states.get(note_id)
        if state is not None and state.unconfirmed and state.submission_id == submission.id:
            files.setdefault(submission.id, (submission, []))[1].append(note_id)
    return [found for found in files.values() if note_ids is None or not set(note_ids).isdisjoint(found[1])]


def claim_file_name(submission: ClaimSubmission) -> str:
    return f"bodha-837p-{submission.control_number:09d}.txt"


def record_delivery(
    db: AsyncSession, actor: Actor, submission: ClaimSubmission, outcome: str, *, remote: str | None, error: str = ""
) -> None:
    db.add(
        ClaimDelivery(
            practice_id=submission.practice_id,
            submission_id=submission.id,
            outcome=outcome,
            remote_name=remote,
            error=error or None,
            actor_id=actor.user.id,
            actor_name=actor.user.name,
        )
    )


def submission_detail(submission: ClaimSubmission) -> str:
    return (
        f"{submission.claims_count} claims · file {submission.control_number:09d} · {submission.usage}"
        f" · sha256 {submission.file_sha256[:12]}"
    )
