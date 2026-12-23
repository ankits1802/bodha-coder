from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    SmallInteger,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.accounts import MOTION_CHOICES, PRACTICE_MEMBER_ROLES, PROVIDER_ROLE, TEXT_SIZES, THEMES
from app.models.base import Base, IdMixin, one_of, timestamp, utcnow
from app.models.service_tiers import CHART_RATE_RANGE, NEW_PRACTICE_TIER, NEW_TIER_SQL, PRACTICE_TIERS

DEFAULT_CHECKS = {"em": True, "icd": True, "cdi": True, "audit": True, "mips": False, "hcc": False}
HQ_REALM = "hq"
ROLES = (HQ_REALM, *PRACTICE_MEMBER_ROLES)
PRACTICE_REALM = "practice"
REALMS = (HQ_REALM, PRACTICE_REALM)
REALM_OF_ROLE = f"CASE WHEN role = '{HQ_REALM}' THEN '{HQ_REALM}' ELSE '{PRACTICE_REALM}' END"
LAST_NAME_LENGTH, FIRST_NAME_LENGTH, NAME_SUFFIX_LENGTH = 60, 35, 10
PRACTICE_STATUSES = ("trial", "active", "ended", "blocked", "closed", "purged")
CLOSED_STATUSES = ("closed", "purged")
ACCESS_LOG_MIN_YEARS = 7
ACCESS_LOG_MAX_YEARS = 10
DEFAULT_TIME_ZONE = "America/Chicago"
DEFAULT_SAMPLE_CORRECT = 5
DEFAULT_SAMPLE_LOWER = 10
DEFAULT_PASS_PERCENT = 95
DEFAULT_TWO_STEP_ROLES = ("admin", "compliance", PROVIDER_ROLE)


class Practice(IdMixin, Base):
    __tablename__ = "practices"
    __table_args__ = (
        one_of("status", PRACTICE_STATUSES),
        CheckConstraint(f"access_log_years >= {ACCESS_LOG_MIN_YEARS}", name="access_log_years_min"),
        CheckConstraint(
            f"(status IN ({', '.join(repr(item) for item in CLOSED_STATUSES)})) = (closed_at IS NOT NULL)",
            name="closed_when_closed_at",
        ),
        CheckConstraint("NOT combined_billing OR organization_id IS NOT NULL", name="combined_in_organization"),
        one_of("service_tier", PRACTICE_TIERS, name="practice_tier_allowed"),
        CheckConstraint(CHART_RATE_RANGE, name="chart_rate_range"),
        CheckConstraint("sample_percent_correct BETWEEN 0 AND 100", name="sample_percent_correct_range"),
        CheckConstraint("sample_percent_lower BETWEEN 0 AND 100", name="sample_percent_lower_range"),
        CheckConstraint("sample_pass_percent BETWEEN 50 AND 100", name="sample_pass_percent_range"),
    )
    name: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(16), default="trial")
    plan: Mapped[str] = mapped_column(String(16), default="trial")
    seats: Mapped[int] = mapped_column(Integer, default=10)
    renews_on: Mapped[date | None] = mapped_column(Date)
    setup: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    checks: Mapped[dict[str, bool]] = mapped_column(JSONB, default=lambda: dict(DEFAULT_CHECKS))
    mfa_roles: Mapped[list[str]] = mapped_column(JSONB, default=lambda: list(DEFAULT_TWO_STEP_ROLES))
    idle_minutes: Mapped[int] = mapped_column(Integer, default=10_080)
    private_messages: Mapped[bool] = mapped_column(Boolean, default=True)
    time_zone: Mapped[str] = mapped_column(String(64), default=DEFAULT_TIME_ZONE)
    access_log_years: Mapped[int] = mapped_column(Integer, default=ACCESS_LOG_MIN_YEARS)
    intake: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    signup: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    closed_at: Mapped[datetime | None] = timestamp()
    closed_by: Mapped[str | None] = mapped_column(String(36))
    purged_at: Mapped[datetime | None] = timestamp()
    ask_raise_approval: Mapped[bool] = mapped_column(Boolean, default=False)
    ask_lower_acceptance: Mapped[bool] = mapped_column(Boolean, default=True)
    sample_percent_correct: Mapped[int] = mapped_column(SmallInteger, default=DEFAULT_SAMPLE_CORRECT)
    sample_percent_lower: Mapped[int] = mapped_column(SmallInteger, default=DEFAULT_SAMPLE_LOWER)
    sample_pass_percent: Mapped[int] = mapped_column(SmallInteger, default=DEFAULT_PASS_PERCENT)
    organization_id: Mapped[str | None] = mapped_column(ForeignKey("organizations.id"), index=True)
    combined_billing: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    organization_pays_until: Mapped[date | None] = mapped_column(Date)
    service_tier: Mapped[str] = mapped_column(String(16), default=NEW_PRACTICE_TIER, server_default=NEW_TIER_SQL)
    chart_rate_cents: Mapped[int | None] = mapped_column(Integer)


class User(IdMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        one_of("role", ROLES),
        one_of("status", ("invited", "active", "blocked")),
        one_of("theme", THEMES),
        one_of("text_size", TEXT_SIZES),
        one_of("reduce_motion", MOTION_CHOICES),
        UniqueConstraint("email", "realm"),
        UniqueConstraint("id", "realm"),
    )
    __mapper_args__ = {"eager_defaults": True}
    legacy_practice_id: Mapped[str | None] = mapped_column("practice_id", ForeignKey("practices.id"), index=True)
    last_practice_id: Mapped[str | None] = mapped_column(ForeignKey("practices.id"))
    email: Mapped[str] = mapped_column(String(254))
    name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(16))
    realm: Mapped[str] = mapped_column(String(16), Computed(REALM_OF_ROLE, persisted=True))
    status: Mapped[str] = mapped_column(String(16), default="invited")
    password_hash: Mapped[str | None] = mapped_column(String(100))
    mfa_secret: Mapped[str | None] = mapped_column(String(200))
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    mfa_last_step: Mapped[int | None] = mapped_column(Integer)
    notify_digest: Mapped[bool] = mapped_column(Boolean, default=True)
    notify_request_updates: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    theme: Mapped[str] = mapped_column(String(8), default=THEMES[0], server_default=THEMES[0])
    text_size: Mapped[str] = mapped_column(String(8), default=TEXT_SIZES[0], server_default=TEXT_SIZES[0])
    reduce_motion: Mapped[str] = mapped_column(String(8), default=MOTION_CHOICES[0], server_default=MOTION_CHOICES[0])
    token_version: Mapped[int] = mapped_column(Integer, default=0)
    last_active_at: Mapped[datetime | None] = timestamp()


class UserIdentity(IdMixin, Base):
    __tablename__ = "user_identities"
    __table_args__ = (
        UniqueConstraint("provider", "subject", "realm"),
        UniqueConstraint("user_id", "provider"),
        ForeignKeyConstraint(["user_id", "realm"], ["users.id", "users.realm"]),
    )
    user_id: Mapped[str] = mapped_column(String(36))
    realm: Mapped[str] = mapped_column(String(16), server_default=PRACTICE_REALM)
    provider: Mapped[str] = mapped_column(String(16))
    subject: Mapped[str] = mapped_column(String(255))


class Session(IdMixin, Base):
    __tablename__ = "sessions"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    practice_id: Mapped[str | None] = mapped_column(ForeignKey("practices.id"), index=True)
    refresh_hash: Mapped[str] = mapped_column(String(64), unique=True)
    previous_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    rotated_at: Mapped[datetime | None] = timestamp()
    expires_at: Mapped[datetime] = timestamp(nullable=False)
    last_used_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    revoked_at: Mapped[datetime | None] = timestamp()
    user_agent: Mapped[str | None] = mapped_column(String(300))
    ip: Mapped[str | None] = mapped_column(String(64))
    idp_two_step: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    sso_connection_id: Mapped[str | None] = mapped_column(String(36))
    two_step_passed: Mapped[bool | None] = mapped_column(Boolean)


class PlaceOfService(Base):
    __tablename__ = "places_of_service"
    code: Mapped[str] = mapped_column(String(2), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Provider(IdMixin, Base):
    __tablename__ = "providers"
    __table_args__ = (
        one_of("channel", ("email", "sms")),
        CheckConstraint("removed_at IS NULL OR NOT active", name="removed_inactive"),
        UniqueConstraint("id", "practice_id"),
    )
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    last_name: Mapped[str | None] = mapped_column(String(LAST_NAME_LENGTH))
    first_name: Mapped[str | None] = mapped_column(String(FIRST_NAME_LENGTH))
    name_suffix: Mapped[str | None] = mapped_column(String(NAME_SUFFIX_LENGTH))
    credential: Mapped[str] = mapped_column(String(16))
    specialty: Mapped[str | None] = mapped_column(String(80))
    npi: Mapped[str | None] = mapped_column(String(10))
    place_code: Mapped[str | None] = mapped_column(ForeignKey("places_of_service.code"))
    email: Mapped[str | None] = mapped_column(String(254))
    phone: Mapped[str | None] = mapped_column(String(32))
    channel: Mapped[str] = mapped_column(String(8), default="email")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    auto_approve: Mapped[bool] = mapped_column(Boolean, default=False)
    payer: Mapped[str | None] = mapped_column(String(64))
    removed_at: Mapped[datetime | None] = timestamp()
