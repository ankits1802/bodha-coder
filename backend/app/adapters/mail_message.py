from __future__ import annotations

import email
import re
from collections.abc import Iterator
from dataclasses import dataclass
from email import policy
from email.message import Message
from email.utils import getaddresses

from app.adapters.note_types import is_note_file

__all__ = ["MAX_MAIL_PARTS", "Attachment", "MailHead", "read_attachments", "read_head"]

HEAD_BYTES = 256 * 1024
MAX_MAIL_PARTS = 1_000
HEAD_END = re.compile(rb"\r?\n\r?\n")


@dataclass(frozen=True)
class Attachment:
    name: str
    content_type: str
    data: bytes

    @property
    def is_note(self) -> bool:
        return is_note_file(self.name, self.content_type)


@dataclass(frozen=True)
class MailHead:
    senders: tuple[str, ...]
    subject: str

    @property
    def sender(self) -> str | None:
        return self.senders[0] if len(self.senders) == 1 else None


def read_head(raw: bytes) -> MailHead:
    end = HEAD_END.search(raw, 0, HEAD_BYTES)
    if end is None and len(raw) > HEAD_BYTES:
        raise ValueError("the message's headers are too long")
    message = email.message_from_bytes(raw[: end.end()] if end else raw, policy=policy.default)
    listed = getaddresses([str(value) for value in message.get_all("From", [])])
    senders = tuple(address.strip().lower() for _, address in listed if address.strip())
    return MailHead(senders, str(message.get("Subject", "")))


def read_attachments(raw: bytes) -> tuple[Attachment, ...]:
    return tuple(_attachments(email.message_from_bytes(raw, policy=policy.default)))


def _attachments(message: Message) -> Iterator[Attachment]:
    for count, part in enumerate(message.walk(), start=1):
        if count > MAX_MAIL_PARTS:
            raise ValueError("the message has too many parts")
        if part.is_multipart():
            continue
        name = part.get_filename() or ""
        attached = part.get_content_disposition() == "attachment"
        if not attached and not is_note_file(name, part.get_content_type()):
            continue
        data = part.get_payload(decode=True)
        if isinstance(data, bytes):
            yield Attachment(name, part.get_content_type(), data)
