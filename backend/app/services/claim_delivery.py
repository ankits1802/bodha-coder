from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.sftp import FileLink, SftpTarget
from app.core.deps import Actor
from app.models import ClaimDelivery, ClaimSubmission, Note, utcnow
from app.services.audit_log import record_access
from app.services.claim_exports import approved_unexported, mark_exported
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
    query = approved_unexported(practice_id).with_only_columns(Note.id)
    if note_ids is not None:
        query = query.where(Note.id.in_(note_ids))
    states = await claim_states(db, list((await db.scalars(query)).all()), utcnow())
    notes: dict[str, list[str]] = {}
    for note_id, state in states.items():
        if state.unconfirmed:
            notes.setdefault(state.submission_id, []).append(note_id)
    if not notes:
        return []
    found = select(ClaimSubmission).where(ClaimSubmission.id.in_(notes), ClaimSubmission.delivery == BY_SFTP)
    return [(submission, notes[submission.id]) for submission in (await db.scalars(found)).all()]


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
