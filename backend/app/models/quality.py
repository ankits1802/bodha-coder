from datetime import date, datetime
from typing import Any

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, LedgerMixin, one_of, timestamp

AUDIT_OPEN, AUDIT_CLOSED = "open", "closed"
AUDIT_PROJECT_STATUSES = (AUDIT_OPEN, AUDIT_CLOSED)
AUDIT_NAME_LENGTH = 120
AUDIT_CODE_LENGTH = 10
AUDIT_AUTO_REASON = "auto"
AUDIT_VERDICT_REASONS = ("approved", "round", "compliance confirm", "compliance keep", AUDIT_AUTO_REASON)
AUDIT_REASON_LENGTH = 24
AUDIT_DECIDER_LENGTH = 120
AUDIT_ROLE_LENGTH = 16


class AuditRun(IdMixin, Base):
    __tablename__ = "audit_runs"
    __table_args__ = (
        one_of("status", ("open", "done")),
        one_of("purpose", ("audit", "training")),
        one_of("scope", ("practice", "provider", "specialty")),
    )
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"), index=True)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    purpose: Mapped[str] = mapped_column(String(12), default="audit")
    scope: Mapped[str] = mapped_column(String(12), default="practice")
    provider_id: Mapped[str | None] = mapped_column(ForeignKey("providers.id"))
    specialty: Mapped[str | None] = mapped_column(String(80))
    period_start: Mapped[date | None] = mapped_column(Date)
    period_end: Mapped[date | None] = mapped_column(Date)
    requested: Mapped[int] = mapped_column(Integer, default=40)
    status: Mapped[str] = mapped_column(String(8), default="open")


class AuditSample(IdMixin, Base):
    __tablename__ = "audit_samples"
    __table_args__ = (one_of("status", ("open", "done")), one_of("purpose", ("audit", "training")))
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"), index=True)
    note_id: Mapped[str] = mapped_column(ForeignKey("notes.id"), index=True)
    analysis_id: Mapped[str | None] = mapped_column(ForeignKey("analyses.id"))
    reviewer_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    run_id: Mapped[str | None] = mapped_column(ForeignKey("audit_runs.id"), index=True)
    purpose: Mapped[str] = mapped_column(String(12), default="audit")
    status: Mapped[str] = mapped_column(String(8), default="open")
    answer: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    result: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    completed_at: Mapped[datetime | None] = timestamp()


class EvalCase(IdMixin, Base):
    __tablename__ = "eval_cases"
    __table_args__ = (UniqueConstraint("practice_id", "note_id"),)
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"), index=True)
    note_id: Mapped[str] = mapped_column(ForeignKey("notes.id"))
    expected: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))


class EvalRun(IdMixin, Base):
    __tablename__ = "eval_runs"
    __table_args__ = (one_of("status", ("queued", "running", "done", "failed")),)
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"), index=True)
    model: Mapped[str] = mapped_column(String(80))
    prompt_version: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(8), default="queued")
    results: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    summary: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    requested_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    finished_at: Mapped[datetime | None] = timestamp()


class AuditProject(IdMixin, Base):
    __tablename__ = "audit_projects"
    __table_args__ = (
        one_of("status", AUDIT_PROJECT_STATUSES),
        CheckConstraint("ends_on >= starts_on", name="dates_ordered"),
        CheckConstraint(f"(status = '{AUDIT_CLOSED}') = (closed_at IS NOT NULL)", name="closed_together"),
        Index("ix_audit_projects_practice_created", "practice_id", "created_at"),
    )
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"))
    name: Mapped[str] = mapped_column(String(AUDIT_NAME_LENGTH))
    provider_id: Mapped[str] = mapped_column(ForeignKey("providers.id"))
    starts_on: Mapped[date] = mapped_column(Date)
    ends_on: Mapped[date] = mapped_column(Date)
    billed_codes: Mapped[list[str] | None] = mapped_column(JSONB)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(8), default=AUDIT_OPEN)
    closed_at: Mapped[datetime | None] = timestamp()
    closed_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))


class AuditCoderLevel(LedgerMixin, Base):
    __tablename__ = "audit_coder_levels"
    __table_args__ = (Index("ix_audit_coder_levels_project", "project_id", "note_id", "created_at"),)
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"))
    project_id: Mapped[str] = mapped_column(ForeignKey("audit_projects.id"))
    note_id: Mapped[str] = mapped_column(ForeignKey("notes.id"))
    code: Mapped[str] = mapped_column(String(AUDIT_CODE_LENGTH))
    import_id: Mapped[str] = mapped_column(String(36))
    imported_by: Mapped[str] = mapped_column(ForeignKey("users.id"))


class AuditVerdict(LedgerMixin, Base):
    __tablename__ = "audit_verdicts"
    __table_args__ = (
        one_of("reason", AUDIT_VERDICT_REASONS),
        CheckConstraint(f"(decided_by IS NULL) = (reason = '{AUDIT_AUTO_REASON}')", name="person_unless_auto"),
        Index("ix_audit_verdicts_note", "note_id", "created_at"),
        Index("ix_audit_verdicts_project", "project_id", "created_at"),
    )
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"))
    project_id: Mapped[str] = mapped_column(ForeignKey("audit_projects.id"))
    note_id: Mapped[str] = mapped_column(ForeignKey("notes.id"))
    analysis_id: Mapped[str | None] = mapped_column(ForeignKey("analyses.id"))
    visit_code: Mapped[str | None] = mapped_column(String(AUDIT_CODE_LENGTH))
    codes: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    decisions: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    reason: Mapped[str] = mapped_column(String(AUDIT_REASON_LENGTH))
    round_id: Mapped[str | None] = mapped_column(ForeignKey("review_rounds.id"))
    decided_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    decider_name: Mapped[str] = mapped_column(String(AUDIT_DECIDER_LENGTH))
    decider_role: Mapped[str] = mapped_column(String(AUDIT_ROLE_LENGTH))
