from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass, field

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.mail_headers import MailSender
from app.adapters.messenger import Messenger
from app.core.config import get_settings
from app.core.deps import Actor
from app.core.errors import AppError
from app.models import ACCESS_DETAIL_LENGTH, Provider, ProviderMessage, utcnow
from app.services.audit_log import record_access
from app.services.provider_channels import CHANNELS, CONTACT_FIELDS, EMAIL, contact_for, masked_contact
from app.services.provider_devices import revoke_devices
from app.services.provider_mail import contact_changed_notice
from app.services.rate_limits import hit_team_email

__all__ = ["CONTACT_CHANGED", "ContactChange", "apply_contact_change", "contact_change", "tell_old_contacts"]

logger = logging.getLogger("bodha.provider_contacts")
CONTACT_CHANGED = "provider contact changed"
NOTHING = "none"


@dataclass(frozen=True)
class ContactChange:
    changes: tuple[str, ...] = ()
    left: Mapping[str, str] = field(default_factory=dict)


def contact_change(provider: Provider, email: str | None, phone: str | None, channel: str) -> ContactChange:
    chosen = {"email": email, "phone": phone}
    changes, left = [], {}
    for via in CHANNELS:
        name = CONTACT_FIELDS[via]
        before, after = contact_for(provider, via), chosen[name]
        if _same(via, before, after):
            continue
        changes.append(f"{name} {_shown(before)} to {_shown(after)}")
        if before:
            left[via] = before
    if provider.channel != channel:
        changes.append(f"sent by {provider.channel} to {channel}")
    return ContactChange(tuple(changes), left)


async def apply_contact_change(db: AsyncSession, actor: Actor, provider: Provider, change: ContactChange) -> None:
    if not change.changes:
        return
    detail = f"{provider.name}: {'; '.join(change.changes)}"[:ACCESS_DETAIL_LENGTH]
    record_access(db, actor, CONTACT_CHANGED, detail=detail)
    if not change.left:
        return
    sent = (ProviderMessage.provider_id == provider.id, ProviderMessage.practice_id == provider.practice_id)
    now = utcnow()
    await db.execute(
        update(ProviderMessage)
        .where(*sent, ProviderMessage.channel.in_(tuple(change.left)), ProviderMessage.retired_at.is_(None))
        .values(retired_at=now)
    )
    await db.execute(
        update(ProviderMessage).where(*sent, ProviderMessage.code_hash.is_not(None)).values(code_hash=None)
    )
    await revoke_devices(db, provider)


async def tell_old_contacts(
    db: AsyncSession, messenger: Messenger, *, practice_id: str, practice_name: str, change: ContactChange
) -> None:
    for via, address in change.left.items():
        if via != EMAIL and not get_settings().can_send_texts:
            continue
        try:
            await hit_team_email(db, practice_id, address)
            await _tell(messenger, via, address, practice_name)
        except AppError as error:
            logger.warning("notice of a changed %s was not sent: %s", CONTACT_FIELDS[via], error.message)


async def _tell(messenger: Messenger, via: str, address: str, practice_name: str) -> None:
    subject, body = contact_changed_notice(practice_name)
    if via == EMAIL:
        await messenger.email(address, subject=subject, body=body, sender=MailSender(practice_name))
    else:
        await messenger.sms(address, body=body)


def _same(via: str, before: str | None, after: str | None) -> bool:
    return _plain(via, before) == _plain(via, after)


def _plain(via: str, address: str | None) -> str:
    text = (address or "").strip().lower()
    return text if via == EMAIL else "".join(character for character in text if character.isdigit())


def _shown(address: str | None) -> str:
    return masked_contact(address) if address else NOTHING
