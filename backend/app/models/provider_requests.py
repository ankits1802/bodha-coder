from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, one_of, timestamp
from app.models.review_audit import PROVIDER_VIAS, REQUEST_PURPOSES, VIA_LINK

REQUEST_STATUSES = ("sent", "answered", "expired", "cancelled")
REQUEST_CHANNELS = ("email", "sms")
MESSAGE_KINDS = ("asked", "reminder")
MESSAGE_ROLES = ("asked", "reminder", "withdrawn")
MESSAGE_LINK = f"(via = '{VIA_LINK}') = (token_hash IS NOT NULL)"
ONE_SENDER = "(sent_by IS NULL) = (follows_request_id IS NOT NULL)"
DEVICE_AGENT_LENGTH = 300
SENT_TO_LENGTH = 320
DEVICE_ADDRESS_LENGTH = 64


class AddendumRequest(IdMixin, Base):
    __tablename__ = "addendum_requests"
    __table_args__ = (
        one_of("status", REQUEST_STATUSES),
        one_of("channel", REQUEST_CHANNELS),
        one_of("purpose", REQUEST_PURPOSES),
        CheckConstraint(ONE_SENDER, name="one_sender"),
    )
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"), index=True)
    note_id: Mapped[str] = mapped_column(ForeignKey("notes.id"), index=True)
    analysis_id: Mapped[str] = mapped_column(ForeignKey("analyses.id"))
    provider_id: Mapped[str] = mapped_column(ForeignKey("providers.id"), index=True)
    questions: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    answers: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    addendum_text: Mapped[str | None] = mapped_column(Text)
    built_text: Mapped[str | None] = mapped_column(Text)
    channel: Mapped[str] = mapped_column(String(8))
    expires_at: Mapped[datetime] = timestamp(nullable=False)
    hold_claim: Mapped[bool] = mapped_column(Boolean, default=True)
    notify_at: Mapped[datetime | None] = timestamp()
    escalated_at: Mapped[datetime | None] = timestamp()
    link_opened_at: Mapped[datetime | None] = timestamp()
    verified_at: Mapped[datetime | None] = timestamp()
    extended_at: Mapped[datetime | None] = timestamp()
    cancelled_at: Mapped[datetime | None] = timestamp()
    status: Mapped[str] = mapped_column(String(12), default="sent")
    sent_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    follows_request_id: Mapped[str | None] = mapped_column(ForeignKey("addendum_requests.id"))
    answered_at: Mapped[datetime | None] = timestamp()
    purpose: Mapped[str] = mapped_column(String(12), default="questions")
    approved_claim_id: Mapped[str | None] = mapped_column(ForeignKey("approved_claims.id"))


class ProviderMessage(IdMixin, Base):
    __tablename__ = "provider_messages"
    __table_args__ = (
        one_of("kind", MESSAGE_KINDS),
        one_of("channel", REQUEST_CHANNELS),
        one_of("via", PROVIDER_VIAS),
        CheckConstraint(MESSAGE_LINK, name="link_has_token"),
        Index("ix_provider_messages_provider", "provider_id", "practice_id", "created_at"),
    )
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"))
    provider_id: Mapped[str] = mapped_column(ForeignKey("providers.id"))
    kind: Mapped[str] = mapped_column(String(12))
    channel: Mapped[str] = mapped_column(String(8))
    via: Mapped[str] = mapped_column(String(8), default=VIA_LINK, server_default=VIA_LINK)
    token_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    code_hash: Mapped[str | None] = mapped_column(String(64))
    code_expires_at: Mapped[datetime | None] = timestamp()
    code_attempts: Mapped[int] = mapped_column(Integer, default=0)
    sent_to: Mapped[str | None] = mapped_column(String(SENT_TO_LENGTH))
    retired_at: Mapped[datetime | None] = timestamp()


class ProviderMessageRequest(IdMixin, Base):
    __tablename__ = "provider_message_requests"
    __table_args__ = (
        one_of("role", MESSAGE_ROLES),
        UniqueConstraint("message_id", "request_id"),
        Index("ix_provider_message_requests_request", "request_id", "created_at"),
    )
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"))
    message_id: Mapped[str] = mapped_column(ForeignKey("provider_messages.id"))
    request_id: Mapped[str] = mapped_column(ForeignKey("addendum_requests.id"))
    role: Mapped[str] = mapped_column(String(12))


class ProviderDevice(IdMixin, Base):
    __tablename__ = "provider_devices"
    __table_args__ = (Index("ix_provider_devices_provider", "provider_id", "practice_id"),)
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"))
    provider_id: Mapped[str] = mapped_column(ForeignKey("providers.id"))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = timestamp(nullable=False)
    revoked_at: Mapped[datetime | None] = timestamp()
    last_used_at: Mapped[datetime | None] = timestamp()
    ip: Mapped[str | None] = mapped_column(String(DEVICE_ADDRESS_LENGTH))
    user_agent: Mapped[str | None] = mapped_column(String(DEVICE_AGENT_LENGTH))


class AddendumDraft(IdMixin, Base):
    __tablename__ = "addendum_drafts"
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"))
    request_id: Mapped[str] = mapped_column(ForeignKey("addendum_requests.id"), unique=True)
    answers: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    wording: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime | None] = timestamp()
