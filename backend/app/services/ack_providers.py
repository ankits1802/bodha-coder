from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.object_store import ObjectStore
from app.models import ClaimSubmission, ClaimSubmissionItem
from app.services.ack_277 import ProviderStatus
from app.services.ack_999 import decoded
from app.services.x12 import Segment, X12Invalid, read_transactions, read_x12

__all__ = ["billing_groups", "provider_items"]

NPI, TAX_ID = "XX", "FI"
BILLING_LEVEL, BILLING_PROVIDER, TAX_REFERENCE = "20", "85", "EI"


async def provider_items(
    db: AsyncSession,
    store: ObjectStore,
    submission: ClaimSubmission,
    provider: ProviderStatus,
    reported: set[str],
) -> list[ClaimSubmissionItem]:
    query = select(ClaimSubmissionItem).where(ClaimSubmissionItem.submission_id == submission.id)
    unreported = [item for item in (await db.scalars(query)).all() if item.claim_ref not in reported]
    billed = await _billed_under(store, submission, provider)
    return [item for item in unreported if billed is None or item.claim_ref in billed]


async def _billed_under(store: ObjectStore, submission: ClaimSubmission, provider: ProviderStatus) -> set[str] | None:
    if not await store.exists(submission.file_key):
        return None
    try:
        groups = await read_x12(_stored_groups, await store.get(submission.file_key))
    except X12Invalid:
        return None
    return groups.get(_key(provider.id_qualifier, provider.identifier))


def _stored_groups(data: bytes) -> dict[tuple[str, str], set[str]]:
    return billing_groups(decoded(data))


def billing_groups(text: str) -> dict[tuple[str, str], set[str]]:
    groups: dict[tuple[str, str], set[str]] = {}
    for keys, claim_refs in _billing_levels(text):
        for key in keys:
            groups.setdefault(key, set()).update(claim_refs)
    return groups


def _billing_levels(text: str) -> list[tuple[list[tuple[str, str]], set[str]]]:
    levels: list[tuple[list[tuple[str, str]], set[str]]] = []
    level = ""
    for segment in _segments(text):
        level = segment.get(3) if segment.id == "HL" else level
        _read(levels, level, segment)
    return levels


def _read(levels: list[tuple[list[tuple[str, str]], set[str]]], level: str, segment: Segment) -> None:
    if segment.id == "HL":
        if level == BILLING_LEVEL:
            levels.append(([], set()))
        return
    if not levels:
        return
    if level == BILLING_LEVEL:
        levels[-1][0].extend(_identifiers(segment))
    elif segment.id == "CLM":
        levels[-1][1].add(segment.get(1).strip().upper())


def _segments(text: str) -> Iterator[Segment]:
    for transaction in read_transactions(text, code="837"):
        yield from transaction.segments


def _identifiers(segment: Segment) -> list[tuple[str, str]]:
    if segment.id == "NM1" and segment.get(1) == BILLING_PROVIDER and segment.get(8) == NPI:
        return [_key(NPI, segment.get(9))]
    if segment.id == "REF" and segment.get(1) == TAX_REFERENCE:
        return [_key(TAX_ID, segment.get(2))]
    return []


def _key(qualifier: str, identifier: str) -> tuple[str, str]:
    if qualifier == TAX_ID:
        return TAX_ID, "".join(character for character in identifier if character.isdigit())
    return qualifier, identifier.strip().upper()
