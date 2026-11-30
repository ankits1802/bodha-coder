from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, LedgerMixin, one_of, timestamp, utcnow
from app.models.service_tiers import SERVICE_TIERS

BILLING_PROVIDERS = ("stripe", "paypal")
BILLING_INTERVALS = ("monthly", "annual")
SUBSCRIPTION_STATUSES = ("pending", "active", "past_due", "canceled", "expired")
CHART_SEND_OUTCOMES = ("sent", "failed", "skipped")
CHART_SEND_DETAIL_LENGTH = 200


class Subscription(IdMixin, Base):
    __tablename__ = "subscriptions"
    __table_args__ = (
        UniqueConstraint("provider", "subscription_id"),
        one_of("provider", BILLING_PROVIDERS),
        one_of("interval", BILLING_INTERVALS),
        one_of("status", SUBSCRIPTION_STATUSES),
        CheckConstraint("(practice_id IS NULL) <> (organization_id IS NULL)", name="one_owner"),
    )
    practice_id: Mapped[str | None] = mapped_column(ForeignKey("practices.id"), unique=True)
    organization_id: Mapped[str | None] = mapped_column(ForeignKey("organizations.id"), unique=True)
    provider: Mapped[str] = mapped_column(String(8))
    customer_id: Mapped[str | None] = mapped_column(String(255))
    subscription_id: Mapped[str] = mapped_column(String(255))
    plan: Mapped[str] = mapped_column(String(16))
    interval: Mapped[str] = mapped_column(String(8))
    status: Mapped[str] = mapped_column(String(12))
    current_period_end: Mapped[datetime | None] = timestamp()
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, default=False)
    past_due_since: Mapped[datetime | None] = timestamp()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class BillingEvent(Base):
    __tablename__ = "billing_events"
    __table_args__ = (one_of("provider", BILLING_PROVIDERS),)
    __mapper_args__ = {"eager_defaults": True}
    provider: Mapped[str] = mapped_column(String(8), primary_key=True)
    event_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    kind: Mapped[str] = mapped_column(String(80))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.clock_timestamp())


class ChartUsage(LedgerMixin, Base):
    __tablename__ = "chart_usages"
    __table_args__ = (
        one_of("tier", SERVICE_TIERS),
        CheckConstraint("rate_cents >= 0", name="rate_min"),
        Index("ix_chart_usages_practice", "practice_id", "read_at"),
    )
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"))
    note_id: Mapped[str] = mapped_column(ForeignKey("notes.id"), unique=True)
    tier: Mapped[str] = mapped_column(String(16))
    rate_cents: Mapped[int] = mapped_column(Integer)
    standard_rate: Mapped[bool] = mapped_column(Boolean)
    read_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ChartUsageSend(LedgerMixin, Base):
    __tablename__ = "chart_usage_sends"
    __table_args__ = (
        one_of("outcome", CHART_SEND_OUTCOMES),
        Index("ix_chart_usage_sends_usage", "usage_id", "created_at"),
    )
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"))
    usage_id: Mapped[str] = mapped_column(ForeignKey("chart_usages.id"))
    outcome: Mapped[str] = mapped_column(String(8))
    detail: Mapped[str | None] = mapped_column(String(CHART_SEND_DETAIL_LENGTH))
