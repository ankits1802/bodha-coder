from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, ForeignKeyConstraint, Index, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, LedgerMixin, one_of, timestamp

STAFF_MEMBER_ROLES = ("admin", "coder", "cdi", "compliance", "biller", "viewer")
PROVIDER_ROLE = "provider"
PRACTICE_MEMBER_ROLES = (*STAFF_MEMBER_ROLES, PROVIDER_ROLE)
PROVIDER_LINK = f"(role = '{PROVIDER_ROLE}') = (provider_id IS NOT NULL)"
LIVE_PROVIDER_LINK = "provider_id IS NOT NULL AND ended_at IS NULL"
MEMBERSHIP_STATUSES = ("invited", "active", "blocked")
THEMES = ("system", "light", "dark")
TEXT_SIZES = ("default", "large", "larger")
MOTION_CHOICES = ("system", "on", "off")
AUTH_EVENT_KINDS = (
    "sign_in_failed",
    "signed_in",
    "password_set",
    "password_changed",
    "two_step_on",
    "two_step_off",
    "recovery_codes_replaced",
    "recovery_code_used",
    "signed_out",
    "session_revoked",
    "practice_switched",
    "sso_changed",
    "sso_tested",
)
AUTH_DETAIL_LENGTH = 200


class PracticeMembership(IdMixin, Base):
    __tablename__ = "practice_memberships"
    __table_args__ = (
        UniqueConstraint("user_id", "practice_id"),
        ForeignKeyConstraint(["user_id", "realm"], ["users.id", "users.realm"]),
        CheckConstraint("realm = 'practice'", name="realm_practice"),
        Index("ix_practice_memberships_practice_role", "practice_id", "role", "status"),
        Index(
            "uq_practice_memberships_live_provider",
            "provider_id",
            unique=True,
            postgresql_where=text(LIVE_PROVIDER_LINK),
        ),
        ForeignKeyConstraint(["provider_id", "practice_id"], ["providers.id", "providers.practice_id"]),
        CheckConstraint(PROVIDER_LINK, name="provider_link"),
        one_of("role", PRACTICE_MEMBER_ROLES),
        one_of("status", MEMBERSHIP_STATUSES),
    )
    user_id: Mapped[str] = mapped_column(String(36))
    realm: Mapped[str] = mapped_column(String(16), server_default="practice")
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"))
    role: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16), default="invited")
    invited_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    invited_name: Mapped[str | None] = mapped_column(String(120))
    provider_id: Mapped[str | None] = mapped_column(String(36))
    ended_at: Mapped[datetime | None] = timestamp()


class RecoveryCode(IdMixin, Base):
    __tablename__ = "recovery_codes"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    code_hash: Mapped[str] = mapped_column(String(64))
    used_at: Mapped[datetime | None] = timestamp()


class AuthEvent(LedgerMixin, Base):
    __tablename__ = "auth_events"
    __table_args__ = (
        Index("ix_auth_events_user_time", "user_id", "created_at"),
        Index("ix_auth_events_practice_time", "practice_id", "created_at"),
        one_of("kind", AUTH_EVENT_KINDS),
    )
    kind: Mapped[str] = mapped_column(String(32))
    realm: Mapped[str | None] = mapped_column(String(16))
    user_id: Mapped[str | None] = mapped_column(String(36))
    practice_id: Mapped[str | None] = mapped_column(String(36))
    email_hash: Mapped[str | None] = mapped_column(String(64))
    detail: Mapped[str | None] = mapped_column(String(AUTH_DETAIL_LENGTH))
    ip: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(300))


class RateEvent(IdMixin, Base):
    __tablename__ = "rate_events"
    __table_args__ = (
        Index("ix_rate_events_key", "bucket", "key_hash", "created_at"),
        Index("ix_rate_events_created_at", "created_at"),
    )
    bucket: Mapped[str] = mapped_column(String(24))
    key_hash: Mapped[str] = mapped_column(String(64))


class UserToken(IdMixin, Base):
    __tablename__ = "user_tokens"
    __table_args__ = (one_of("purpose", ("invite", "reset")),)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    purpose: Mapped[str] = mapped_column(String(16))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    practice_id: Mapped[str | None] = mapped_column(ForeignKey("practices.id"), index=True)
    expires_at: Mapped[datetime] = timestamp(nullable=False)
    used_at: Mapped[datetime | None] = timestamp()
