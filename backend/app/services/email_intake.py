from __future__ import annotations

import logging
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters import documents
from app.adapters.mail_message import Attachment, MailHead
from app.adapters.object_listing import ListingStore
from app.adapters.ocr import PageReader
from app.adapters.pdf_text import DocumentUnreadable
from app.core.calendar import zone_named
from app.core.config import get_settings
from app.core.db import exclusive_job
from app.core.security import same_digest
from app.models import SENDER_LENGTH, IntakeAddress, IntakeMessage, IntakeSender, IntakeTest, Practice, utcnow
from app.services.email_intake_files import ACCEPTED, HELD, REFUSED, FileOutcome, deliver_attachments
from app.services.email_intake_retries import (
    MessageReads,
    ReadTries,
    failed_tries,
    read_tries,
    record_failed_try,
    record_read_later,
)
from app.services.file_reads import FieldReader
from app.services.intake import accepts_intake
from app.services.intake_mail import (
    INBOUND_PREFIX,
    MESSAGE_TYPE,
    Envelope,
    envelope_message_id,
    local_part_at,
    probe_reference,
    read_envelope,
    sender_allowed,
)
from app.services.trial_limits import trial_has_room

__all__ = ["EMAIL_INTAKE_LOCK", "MAX_MESSAGE_FILES", "Gate", "files_refusal", "poll_email_intake", "refusal_of"]

logger = logging.getLogger("bodha.intake")
EMAIL_INTAKE_LOCK = "email intake"
MAX_MESSAGE_FILES = 50
SCANS = ("spam", "virus")
AUTHENTICATION = "dmarc"


@dataclass(frozen=True)
class Gate:
    current: bool
    practice_open: bool
    allowed_senders: Collection[str] = field(default_factory=frozenset)


@dataclass(frozen=True)
class Sources:
    inbound: ListingStore
    documents: ListingStore
    reader: PageReader | None = None
    fields: FieldReader | None = None


@dataclass
class Letter:
    raw: bytes
    head: MailHead
    _files: tuple[Attachment, ...] | None = None

    async def files(self) -> tuple[Attachment, ...]:
        if self._files is None:
            self._files = await documents.mail_files(self.raw)
        return self._files


@dataclass(frozen=True)
class Delivery:
    envelope: Envelope
    letter: Letter
    address: IntakeAddress
    now: datetime


async def poll_email_intake(
    db: AsyncSession,
    store: ListingStore,
    now: datetime,
    *,
    inbound: ListingStore | None = None,
    reader: PageReader | None = None,
    fields: FieldReader | None = None,
) -> int:
    if now.tzinfo is None:
        raise ValueError("now needs a time zone")
    domain = get_settings().email_intake_domain
    if not domain:
        return 0
    async with exclusive_job(db, EMAIL_INTAKE_LOCK) as held:
        if not held:
            return 0
        return await _poll(db, Sources(inbound or store, store, reader, fields), domain, now)


def refusal_of(envelope: Envelope, sender: str | None, gate: Gate) -> str | None:
    if not gate.current:
        return "retired_address"
    if not gate.practice_open:
        return "practice_closed"
    if not envelope.passed(*SCANS):
        return "failed_scan"
    if not envelope.passed(AUTHENTICATION):
        return "not_authenticated"
    if not sender_allowed(sender, gate.allowed_senders):
        return "sender_not_allowed"
    return None


def files_refusal(attachments: Sequence[Attachment]) -> str | None:
    if not any(attachment.is_note for attachment in attachments):
        return "no_pdf"
    if len(attachments) > MAX_MESSAGE_FILES:
        return "too_many_files"
    return None


async def _poll(db: AsyncSession, stores: Sources, domain: str, now: datetime) -> int:
    handled = 0
    for key in await stores.inbound.list_keys(INBOUND_PREFIX):
        message_id = envelope_message_id(key)
        if message_id is None:
            continue
        tries = await failed_tries(db, message_id)
        if tries.used_up or tries.waiting(now):
            continue
        try:
            await _handle(db, stores, key, domain, now)
        except Exception as error:
            await _record_failure(db, message_id, now, tries, error)
            continue
        handled += 1
    return handled


async def _record_failure(db: AsyncSession, message_id: str, now: datetime, tries: ReadTries, error: Exception) -> None:
    await db.rollback()
    logger.error("email intake message %s failed", message_id, exc_info=error)
    record_failed_try(db, message_id, now, tries, error)
    await db.commit()


async def _handle(db: AsyncSession, stores: Sources, key: str, domain: str, now: datetime) -> None:
    envelope = read_envelope(await stores.inbound.get(key))
    if envelope.envelope_key != key:
        raise ValueError("an intake envelope names another message than its key")
    addresses = await _addresses(db, envelope, domain)
    if not addresses:
        await _record_unknown(db, envelope)
        await stores.inbound.delete([key, envelope.raw_key])
        return
    raw = await stores.inbound.get(envelope.raw_key)
    await _retain(stores.documents, envelope.retained_key, raw)
    letter = Letter(raw, await _head(raw))
    later = [await _record_once(db, stores, Delivery(envelope, letter, address, now)) for address in addresses]
    if not any(later):
        await stores.inbound.delete([key, envelope.raw_key])


async def _head(raw: bytes) -> MailHead:
    try:
        return await documents.mail_head(raw)
    except DocumentUnreadable:
        return MailHead((), "")


async def _retain(documents: ListingStore, key: str, raw: bytes) -> None:
    if not await documents.exists(key):
        await documents.put(key, raw, content_type=MESSAGE_TYPE)


async def _addresses(db: AsyncSession, envelope: Envelope, domain: str) -> Sequence[IntakeAddress]:
    local_parts = {part for recipient in envelope.recipients if (part := local_part_at(recipient, domain))}
    if not local_parts:
        return []
    query = select(IntakeAddress).where(IntakeAddress.local_part.in_(local_parts)).order_by(IntakeAddress.created_at)
    return (await db.scalars(query)).all()


async def _recorded(db: AsyncSession, envelope: Envelope, address_id: str | None) -> bool:
    found = await db.scalar(
        select(IntakeMessage.id).where(
            IntakeMessage.message_key == envelope.message_id,
            IntakeMessage.address_id.is_not_distinct_from(address_id),
        )
    )
    return found is not None


async def _record_unknown(db: AsyncSession, envelope: Envelope) -> None:
    if not await _recorded(db, envelope, None):
        db.add(_message(envelope, "refused", "unknown_address"))
        await db.commit()


async def _record_once(db: AsyncSession, stores: Sources, delivery: Delivery) -> bool:
    if await _recorded(db, delivery.envelope, delivery.address.id):
        return False
    later = await _deliver(db, stores, delivery)
    await db.commit()
    return later


async def _deliver(db: AsyncSession, stores: Sources, delivery: Delivery) -> bool:
    address = delivery.address
    probe = await _probe(db, address, delivery.letter.head)
    if probe is not None:
        record = _message(delivery.envelope, "test", None, delivery=delivery)
        db.add(record)
        await db.flush()
        probe.arrived_at, probe.message_id = utcnow(), record.id
        return False
    practice = await db.get_one(Practice, address.practice_id)
    gate = Gate(address.retired_at is None, accepts_intake(practice, delivery.now), await _allowed(db, practice.id))
    refusal = refusal_of(delivery.envelope, delivery.letter.head.sender, gate)
    if refusal is not None:
        db.add(_message(delivery.envelope, "refused", refusal, delivery=delivery))
        return False
    return await _deliver_files(
        db, stores, delivery, MessageReads(practice.id, delivery.envelope.message_id, address.id)
    )


async def _deliver_files(db: AsyncSession, stores: Sources, delivery: Delivery, message: MessageReads) -> bool:
    tries = await read_tries(db, message)
    if tries.waiting(delivery.now):
        return True
    practice = await db.get_one(Practice, message.practice_id)
    if not await trial_has_room(db, practice):
        return True
    attachments = await delivery.letter.files()
    refusal = files_refusal(attachments)
    if refusal is not None:
        db.add(_message(delivery.envelope, "refused", refusal, delivery=delivery))
        return False
    delivered = await deliver_attachments(
        db,
        stores.documents,
        practice,
        attachments,
        today=delivery.now.astimezone(zone_named(practice.time_zone)).date(),
        reader=stores.reader,
        fields=stores.fields,
        last_try=tries.last_try,
    )
    if delivered.read_later:
        record_read_later(db, message, delivery.now, delivered.read_later)
        return True
    found = {file.outcome for file in delivered.files}
    outcome = next((kind for kind in (ACCEPTED, HELD) if kind in found), "refused")
    reason = "files_refused" if outcome == "refused" else None
    record = _message(delivery.envelope, outcome, reason, delivery=delivery)
    db.add(_with_files(record, delivered.files))
    return False


async def _probe(db: AsyncSession, address: IntakeAddress, head: MailHead) -> IntakeTest | None:
    reference = probe_reference(head.subject)
    if reference is None:
        return None
    probe = await db.get(IntakeTest, reference.test_id, with_for_update=True)
    if probe is None or probe.address_id != address.id or probe.arrived_at is not None:
        return None
    return probe if same_digest(reference.token, probe.token_hash) else None


async def _allowed(db: AsyncSession, practice_id: str) -> frozenset[str]:
    query = select(IntakeSender.pattern).where(
        IntakeSender.practice_id == practice_id, IntakeSender.removed_at.is_(None)
    )
    return frozenset((await db.scalars(query)).all())


def _message(
    envelope: Envelope, outcome: str, reason: str | None, *, delivery: Delivery | None = None
) -> IntakeMessage:
    sender = delivery.letter.head.sender if delivery else None
    return IntakeMessage(
        message_key=envelope.message_id,
        practice_id=delivery.address.practice_id if delivery else None,
        address_id=delivery.address.id if delivery else None,
        received_at=envelope.received_at,
        sender=sender[:SENDER_LENGTH] if sender else None,
        outcome=outcome,
        reason=reason,
        accepted_files=0,
        refused_files=0,
        files=[],
        verdicts=dict(envelope.verdicts),
    )


def _with_files(record: IntakeMessage, files: Sequence[FileOutcome]) -> IntakeMessage:
    record.files = [file.as_json() for file in files]
    record.accepted_files = sum(file.outcome == ACCEPTED for file in files)
    record.refused_files = sum(file.outcome == REFUSED for file in files)
    return record
