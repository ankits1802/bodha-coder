from __future__ import annotations

import asyncio
import logging
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.object_listing import ListingStore
from app.adapters.ocr import PageReader
from app.core.calendar import zone_named
from app.core.config import get_settings
from app.core.db import exclusive_job
from app.core.security import same_digest
from app.models import SENDER_LENGTH, IntakeAddress, IntakeMessage, IntakeSender, IntakeTest, Practice, utcnow
from app.services.email_intake_files import ACCEPTED, FileOutcome, deliver_attachments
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
    Mail,
    envelope_message_id,
    local_part_at,
    probe_reference,
    read_envelope,
    read_mail,
    sender_allowed,
)

__all__ = ["EMAIL_INTAKE_LOCK", "MAX_MESSAGE_FILES", "Gate", "poll_email_intake", "refusal_of"]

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


@dataclass(frozen=True)
class Delivery:
    envelope: Envelope
    mail: Mail
    address: IntakeAddress | None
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


def refusal_of(envelope: Envelope, mail: Mail, gate: Gate) -> str | None:
    if not gate.current:
        return "retired_address"
    if not gate.practice_open:
        return "practice_closed"
    if not envelope.passed(*SCANS):
        return "failed_scan"
    if not envelope.passed(AUTHENTICATION):
        return "not_authenticated"
    if not sender_allowed(mail.sender, gate.allowed_senders):
        return "sender_not_allowed"
    if not any(attachment.is_note for attachment in mail.attachments):
        return "no_pdf"
    if len(mail.attachments) > MAX_MESSAGE_FILES:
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
    raw = await stores.inbound.get(envelope.raw_key)
    await _retain(stores.documents, envelope.retained_key, raw)
    mail = await asyncio.to_thread(read_mail, raw)
    later = [
        await _record_once(db, stores, Delivery(envelope, mail, address, now))
        for address in await _addresses(db, envelope, domain)
    ]
    if not any(later):
        await stores.inbound.delete([key, envelope.raw_key])


async def _retain(documents: ListingStore, key: str, raw: bytes) -> None:
    if not await documents.exists(key):
        await documents.put(key, raw, content_type=MESSAGE_TYPE)


async def _addresses(db: AsyncSession, envelope: Envelope, domain: str) -> Sequence[IntakeAddress | None]:
    local_parts = {part for recipient in envelope.recipients if (part := local_part_at(recipient, domain))}
    if not local_parts:
        return [None]
    query = select(IntakeAddress).where(IntakeAddress.local_part.in_(local_parts)).order_by(IntakeAddress.created_at)
    found = list((await db.scalars(query)).all())
    return found or [None]


async def _record_once(db: AsyncSession, stores: Sources, delivery: Delivery) -> bool:
    address_id = delivery.address.id if delivery.address else None
    recorded = await db.scalar(
        select(IntakeMessage.id).where(
            IntakeMessage.message_key == delivery.envelope.message_id,
            IntakeMessage.address_id.is_not_distinct_from(address_id),
        )
    )
    if recorded is not None:
        return False
    later = False
    if delivery.address is None:
        db.add(_message(delivery, None, "refused", "unknown_address"))
    else:
        later = await _deliver(db, stores, delivery, delivery.address)
    await db.commit()
    return later


async def _deliver(db: AsyncSession, stores: Sources, delivery: Delivery, address: IntakeAddress) -> bool:
    probe = await _probe(db, address, delivery.mail)
    if probe is not None:
        record = _message(delivery, address.practice_id, "test", None)
        db.add(record)
        await db.flush()
        probe.arrived_at, probe.message_id = utcnow(), record.id
        return False
    practice = await db.get_one(Practice, address.practice_id)
    gate = Gate(address.retired_at is None, accepts_intake(practice, delivery.now), await _allowed(db, practice.id))
    refusal = refusal_of(delivery.envelope, delivery.mail, gate)
    if refusal is not None:
        db.add(_message(delivery, practice.id, "refused", refusal))
        return False
    return await _deliver_files(
        db, stores, delivery, MessageReads(practice.id, delivery.envelope.message_id, address.id)
    )


async def _deliver_files(db: AsyncSession, stores: Sources, delivery: Delivery, message: MessageReads) -> bool:
    tries = await read_tries(db, message)
    if tries.waiting(delivery.now):
        return True
    practice = await db.get_one(Practice, message.practice_id)
    delivered = await deliver_attachments(
        db,
        stores.documents,
        practice,
        delivery.mail.attachments,
        today=delivery.now.astimezone(zone_named(practice.time_zone)).date(),
        reader=stores.reader,
        fields=stores.fields,
        last_try=tries.last_try,
    )
    if delivered.read_later:
        record_read_later(db, message, delivery.now, delivered.read_later)
        return True
    accepted = any(file.outcome == ACCEPTED for file in delivered.files)
    record = _message(
        delivery, practice.id, "accepted" if accepted else "refused", None if accepted else "files_refused"
    )
    db.add(_with_files(record, delivered.files))
    return False


async def _probe(db: AsyncSession, address: IntakeAddress, mail: Mail) -> IntakeTest | None:
    reference = probe_reference(mail.subject)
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


def _message(delivery: Delivery, practice_id: str | None, outcome: str, reason: str | None) -> IntakeMessage:
    sender = delivery.mail.sender if practice_id else None
    return IntakeMessage(
        message_key=delivery.envelope.message_id,
        practice_id=practice_id,
        address_id=delivery.address.id if delivery.address else None,
        received_at=delivery.envelope.received_at,
        sender=sender[:SENDER_LENGTH] if sender else None,
        outcome=outcome,
        reason=reason,
        accepted_files=0,
        refused_files=0,
        files=[],
        verdicts=dict(delivery.envelope.verdicts),
    )


def _with_files(record: IntakeMessage, files: Sequence[FileOutcome]) -> IntakeMessage:
    record.files = [file.as_json() for file in files]
    record.accepted_files = sum(file.outcome == ACCEPTED for file in files)
    record.refused_files = len(files) - record.accepted_files
    return record
