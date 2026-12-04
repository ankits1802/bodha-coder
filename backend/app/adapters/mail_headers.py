from __future__ import annotations

from dataclasses import dataclass
from email.utils import formataddr, parseaddr

__all__ = ["BRAND", "MailSender", "from_header", "reply_to_of", "subject_line"]

BRAND = "Bodha Assure"


@dataclass(frozen=True)
class MailSender:
    on_behalf_of: str
    reply_to: str | None = None


def from_header(mail_from: str, sender: MailSender | None) -> str:
    if sender is None:
        return mail_from
    brand, address = parseaddr(mail_from)
    name = " ".join(sender.on_behalf_of.split())
    return formataddr((f"{name} via {brand or BRAND}", address))


def reply_to_of(sender: MailSender | None) -> str | None:
    if sender is None or not sender.reply_to:
        return None
    _, address = parseaddr(sender.reply_to)
    return address or None


def subject_line(subject: str) -> str:
    return " ".join(subject.split())
