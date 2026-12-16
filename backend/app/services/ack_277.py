from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from itertools import pairwise

from app.codes.x12_codes import ACCEPTED_CATEGORIES, REJECTED_CATEGORIES, STATUS_CATEGORIES
from app.services.ack_999 import AckReason, decoded
from app.services.x12 import Segment, Transaction, X12Invalid, read_transactions

__all__ = [
    "ACCEPTED",
    "PENDING",
    "REJECTED",
    "BatchStatus",
    "ClaimStatus",
    "ProviderStatus",
    "StatusLine",
    "outcome_of",
    "parse_277ca",
]

ACCEPTED, REJECTED, PENDING = "accepted", "rejected", "pending"
RECEIVER_LEVEL, PROVIDER_LEVEL, PATIENT_LEVEL = "21", "19", "PT"
BILLING_PROVIDER = "85"
CLAIM_TRACE = "2"
REJECT_ACTION = "U"
STATUS_COMPOSITES = (1, 10, 11)
MESSAGE_ELEMENT = 12
REFERENCE_LIMIT = 50


@dataclass(frozen=True)
class StatusLine:
    category: str
    status: str
    entity: str
    action: str
    message: str

    def reason(self) -> AckReason:
        code = ":".join(part for part in (self.category, self.status, self.entity) if part)
        meaning = STATUS_CATEGORIES.get(self.category, f"status category {self.category}")
        detail = f" (status {self.status})" if self.status else ""
        said = f": {self.message.lower()}" if self.message else ""
        return AckReason(code, f"{meaning}{detail}{said}")


@dataclass(frozen=True)
class ClaimStatus:
    claim_ref: str
    statuses: tuple[StatusLine, ...]
    payer_claim_number: str | None

    @property
    def outcome(self) -> str:
        return outcome_of(self.statuses)


@dataclass(frozen=True)
class ProviderStatus:
    id_qualifier: str
    identifier: str
    statuses: tuple[StatusLine, ...]
    claim_refs: tuple[str, ...]

    @property
    def outcome(self) -> str:
        return outcome_of(self.statuses)


@dataclass(frozen=True)
class BatchStatus:
    batch_ref: str | None
    statuses: tuple[StatusLine, ...]
    claims: tuple[ClaimStatus, ...]
    providers: tuple[ProviderStatus, ...] = ()

    @property
    def outcome(self) -> str:
        return outcome_of(self.statuses)


@dataclass
class _Batch:
    header: list[Segment]
    providers: list[list[Segment]] = field(default_factory=list)
    claims: list[tuple[int | None, ClaimStatus]] = field(default_factory=list)

    def add(self, level: str, block: list[Segment]) -> None:
        if level == PROVIDER_LEVEL:
            self.providers.append(block)
            return
        owner = len(self.providers) - 1 if self.providers else None
        self.claims += [(owner, claim) for claim in _claims(block)]

    def status(self) -> BatchStatus:
        providers = [
            _provider(block, tuple(claim.claim_ref for owner, claim in self.claims if owner == index))
            for index, block in enumerate(self.providers)
        ]
        claims = tuple(_under(providers[owner] if owner is not None else None, claim) for owner, claim in self.claims)
        return BatchStatus(_trace(self.header), _statuses(self.header), claims, tuple(providers))


def outcome_of(statuses: Sequence[StatusLine]) -> str:
    if any(line.category in REJECTED_CATEGORIES or line.action == REJECT_ACTION for line in statuses):
        return REJECTED
    if any(line.category in ACCEPTED_CATEGORIES for line in statuses):
        return ACCEPTED
    return PENDING


def parse_277ca(data: bytes) -> list[BatchStatus]:
    found: list[BatchStatus] = []
    for transaction in read_transactions(decoded(data), code="277"):
        found += _batches(transaction)
    return found


def _batches(transaction: Transaction) -> list[BatchStatus]:
    batches: list[_Batch] = []
    for block in _levels(transaction.segments[1:-1]):
        _place(batches, block)
    if not batches:
        raise X12Invalid(f"277 transaction {transaction.control} has no information receiver level")
    return [batch.status() for batch in batches]


def _place(batches: list[_Batch], block: list[Segment]) -> None:
    level = block[0].get(3)
    if level == RECEIVER_LEVEL:
        batches.append(_Batch(block))
        return
    if level not in (PROVIDER_LEVEL, PATIENT_LEVEL):
        return
    if not batches:
        raise X12Invalid(f"the level at segment {block[0].position} comes before any information receiver")
    batches[-1].add(level, block)


def _claims(block: list[Segment]) -> list[ClaimStatus]:
    starts = [index for index, item in enumerate(block) if item.id == "TRN" and item.get(1) == CLAIM_TRACE]
    if not starts:
        raise X12Invalid(f"the claim at segment {block[0].position} has no TRN*2 claim reference")
    return [_claim(block[start:end]) for start, end in pairwise([*starts, len(block)])]


def _claim(segments: list[Segment]) -> ClaimStatus:
    reference = segments[0].get(2)
    if not reference:
        raise X12Invalid(f"the claim at segment {segments[0].position} has no TRN*2 claim reference")
    payer_number = next((item.get(2) for item in segments if item.id == "REF" and item.get(1) == "1K"), "")
    statuses = _statuses(segments)
    if not statuses:
        raise X12Invalid(f"the claim at segment {segments[0].position} has no STC status")
    return ClaimStatus(reference, statuses, payer_number[:REFERENCE_LIMIT] or None)


def _provider(block: list[Segment], claim_refs: tuple[str, ...]) -> ProviderStatus:
    name = next((item for item in block if item.id == "NM1" and item.get(1) == BILLING_PROVIDER), None)
    qualifier, identifier = (name.get(8), name.get(9)) if name else ("", "")
    return ProviderStatus(qualifier.strip().upper(), identifier.strip(), _statuses(block), claim_refs)


def _under(provider: ProviderStatus | None, claim: ClaimStatus) -> ClaimStatus:
    if provider is None or provider.outcome != REJECTED:
        return claim
    return ClaimStatus(claim.claim_ref, (*provider.statuses, *claim.statuses), claim.payer_claim_number)


def _levels(segments: Sequence[Segment]) -> list[list[Segment]]:
    blocks: list[list[Segment]] = []
    for segment in segments:
        if segment.id == "HL":
            blocks.append([segment])
        elif blocks:
            blocks[-1].append(segment)
    return blocks


def _trace(block: list[Segment]) -> str | None:
    found = next((item for item in block if item.id == "TRN" and item.get(1) == CLAIM_TRACE), None)
    return (found.get(2) or None) if found else None


def _statuses(block: list[Segment]) -> tuple[StatusLine, ...]:
    lines: list[StatusLine] = []
    for item in block:
        if item.id != "STC":
            continue
        for number in STATUS_COMPOSITES:
            parts = item.parts(number)
            if parts and parts[0]:
                padded = (*parts, "", "")
                message = item.get(MESSAGE_ELEMENT) if number == 1 else ""
                lines.append(StatusLine(padded[0], padded[1], padded[2], item.get(3), message))
    return tuple(lines)
