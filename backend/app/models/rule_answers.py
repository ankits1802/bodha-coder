from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, one_of, timestamp, utcnow

__all__ = [
    "CHECK_ANSWERED",
    "CHECK_FAILED",
    "CHECK_QUEUED",
    "CHECK_RUNNING",
    "CHECK_SKIPPED",
    "CHECK_STATUSES",
    "CHECK_ERROR_LENGTH",
    "CHECK_MODEL_LENGTH",
    "CHECK_PROMPT_VERSION_LENGTH",
    "CHECK_STATUS_LENGTH",
    "RULE_ANSWER_LENGTH",
    "RULE_ANSWER_RESULTS",
    "AuditRuleAnswer",
    "AuditRuleCheck",
]

RULE_ANSWER_RESULTS = ("flagged", "met", "not_applicable")
RULE_ANSWER_LENGTH = 16
CHECK_QUEUED, CHECK_RUNNING, CHECK_ANSWERED, CHECK_SKIPPED, CHECK_FAILED = (
    "queued",
    "running",
    "answered",
    "skipped",
    "failed",
)
CHECK_STATUSES = (CHECK_QUEUED, CHECK_RUNNING, CHECK_ANSWERED, CHECK_SKIPPED, CHECK_FAILED)
CHECK_STATUS_LENGTH = 10
CHECK_ERROR_LENGTH = 300
CHECK_MODEL_LENGTH = 60
CHECK_PROMPT_VERSION_LENGTH = 20


class AuditRuleCheck(IdMixin, Base):
    __tablename__ = "audit_rule_checks"
    __table_args__ = (
        one_of("status", CHECK_STATUSES),
        Index("ix_audit_rule_checks_queue", "status", "requested_at"),
        Index("ix_audit_rule_checks_run", "project_id", "run_id"),
        Index("ix_audit_rule_checks_note", "note_id"),
    )
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"))
    project_id: Mapped[str] = mapped_column(ForeignKey("audit_projects.id"))
    note_id: Mapped[str] = mapped_column(ForeignKey("notes.id"))
    run_id: Mapped[str] = mapped_column(String(36))
    rule_ids: Mapped[list[str]] = mapped_column(JSONB)
    requested_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(CHECK_STATUS_LENGTH), default=CHECK_QUEUED)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    refusals: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime | None] = timestamp()
    finished_at: Mapped[datetime | None] = timestamp()
    error: Mapped[str | None] = mapped_column(String(CHECK_ERROR_LENGTH))
    model: Mapped[str | None] = mapped_column(String(CHECK_MODEL_LENGTH))
    prompt_version: Mapped[str | None] = mapped_column(String(CHECK_PROMPT_VERSION_LENGTH))
    prompt_sha256: Mapped[str | None] = mapped_column(String(64))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    cost_microusd: Mapped[int | None] = mapped_column(BigInteger)
    price_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    answer: Mapped[dict[str, Any] | None] = mapped_column(JSONB)


class AuditRuleAnswer(IdMixin, Base):
    __tablename__ = "audit_rule_answers"
    __table_args__ = (
        UniqueConstraint("rule_id", "note_id", name="uq_audit_rule_answers_rule_note"),
        one_of("result", RULE_ANSWER_RESULTS),
        CheckConstraint("(analysis_id IS NULL) <> (check_id IS NULL)", name="one_source"),
        Index("ix_audit_rule_answers_project", "project_id", "rule_id"),
        Index("ix_audit_rule_answers_note", "note_id"),
    )
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"))
    project_id: Mapped[str] = mapped_column(ForeignKey("audit_projects.id"))
    rule_id: Mapped[str] = mapped_column(ForeignKey("audit_project_rules.id", ondelete="CASCADE"))
    note_id: Mapped[str] = mapped_column(ForeignKey("notes.id"))
    result: Mapped[str] = mapped_column(String(RULE_ANSWER_LENGTH))
    quote: Mapped[str | None] = mapped_column(Text)
    answered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    analysis_id: Mapped[str | None] = mapped_column(ForeignKey("analyses.id"))
    check_id: Mapped[str | None] = mapped_column(ForeignKey("audit_rule_checks.id"))
