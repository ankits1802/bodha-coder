from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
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
RULE_PROPOSED, RULE_APPROVED, RULE_REMOVED, RULE_EXCLUDED = "proposed", "approved", "removed", "excluded"
PRACTICE_RULE_STATUSES = (RULE_PROPOSED, RULE_APPROVED, RULE_REMOVED)
RULE_STATUSES = (*PRACTICE_RULE_STATUSES, RULE_EXCLUDED)
RULE_KIND_LENGTH = 32
RULE_SOURCE_LENGTH = 2000
RULE_MODEL_LENGTH = 60
PRESET_RULE_LENGTH = 120
PRACTICE_DRAFT = text("project_id IS NULL")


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


def rule_constraints(statuses: tuple[str, ...]) -> tuple[CheckConstraint, ...]:
    return (
        one_of("status", statuses),
        CheckConstraint(
            f"(status = '{RULE_APPROVED}') = (approved_at IS NOT NULL AND approved_by IS NOT NULL)",
            name="approved_together",
        ),
        CheckConstraint(f"(status = '{RULE_REMOVED}') = (removed_at IS NOT NULL)", name="removed_together"),
    )


class RuleColumns(IdMixin):
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"))
    draft_id: Mapped[str] = mapped_column(ForeignKey("audit_rule_drafts.id"))
    kind: Mapped[str] = mapped_column(String(RULE_KIND_LENGTH))
    params: Mapped[dict[str, Any]] = mapped_column(JSONB)
    source: Mapped[str] = mapped_column(String(RULE_SOURCE_LENGTH))
    status: Mapped[str] = mapped_column(String(10), default=RULE_PROPOSED)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    approved_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = timestamp()
    edited_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    edited_at: Mapped[datetime | None] = timestamp()
    removed_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    removed_at: Mapped[datetime | None] = timestamp()


class AuditPracticeRule(RuleColumns, Base):
    __tablename__ = "audit_practice_rules"
    __table_args__ = (
        *rule_constraints(PRACTICE_RULE_STATUSES),
        Index("ix_audit_practice_rules_practice", "practice_id", "created_at"),
    )


class AuditProjectRule(RuleColumns, Base):
    __tablename__ = "audit_project_rules"
    __table_args__ = (
        *rule_constraints(RULE_STATUSES),
        CheckConstraint(
            "(excluded_at IS NULL) = (excluded_by IS NULL) "
            "AND (excluded_at IS NULL OR practice_rule_id IS NOT NULL OR preset_rule IS NOT NULL)",
            name="excluded_together",
        ),
        CheckConstraint("(draft_id IS NULL) = (preset_rule IS NOT NULL)", name="draft_or_preset"),
        CheckConstraint("practice_rule_id IS NULL OR preset_rule IS NULL", name="one_origin"),
        CheckConstraint(f"status <> '{RULE_EXCLUDED}' OR excluded_at IS NOT NULL", name="excluded_marked"),
        UniqueConstraint("project_id", "practice_rule_id", name="uq_audit_project_rules_project_copy"),
        UniqueConstraint("project_id", "preset_rule", name="uq_audit_project_rules_project_preset"),
        Index("ix_audit_project_rules_project", "project_id", "created_at"),
    )
    project_id: Mapped[str] = mapped_column(ForeignKey("audit_projects.id"))
    draft_id: Mapped[str | None] = mapped_column(ForeignKey("audit_rule_drafts.id"))
    practice_rule_id: Mapped[str | None] = mapped_column(ForeignKey("audit_practice_rules.id"))
    preset_rule: Mapped[str | None] = mapped_column(String(PRESET_RULE_LENGTH))
    excluded_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    excluded_at: Mapped[datetime | None] = timestamp()

    @property
    def is_copy(self) -> bool:
        return self.practice_rule_id is not None or self.preset_rule is not None


class AuditRuleHit(IdMixin, Base):
    __tablename__ = "audit_rule_hits"
    __table_args__ = (
        UniqueConstraint("rule_id", "note_id", name="uq_audit_rule_hits_rule_note"),
        Index("ix_audit_rule_hits_project", "project_id", "rule_id"),
        Index("ix_audit_rule_hits_note", "note_id"),
    )
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"))
    project_id: Mapped[str] = mapped_column(ForeignKey("audit_projects.id"))
    rule_id: Mapped[str] = mapped_column(ForeignKey("audit_project_rules.id"))
    note_id: Mapped[str] = mapped_column(ForeignKey("notes.id"))


class AuditRuleDraft(LedgerMixin, Base):
    __tablename__ = "audit_rule_drafts"
    __table_args__ = (
        Index("ix_audit_rule_drafts_project", "project_id", "created_at"),
        Index("ix_audit_rule_drafts_practice", "practice_id", "created_at", postgresql_where=PRACTICE_DRAFT),
    )
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"))
    project_id: Mapped[str | None] = mapped_column(ForeignKey("audit_projects.id"))
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    text: Mapped[str] = mapped_column(Text)
    answer: Mapped[dict[str, Any]] = mapped_column(JSONB)
    model: Mapped[str] = mapped_column(String(RULE_MODEL_LENGTH))
    input_tokens: Mapped[int] = mapped_column(Integer)
    output_tokens: Mapped[int] = mapped_column(Integer)
    cost_microusd: Mapped[int | None] = mapped_column(BigInteger)
    price_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB)


class AuditRuleJob(IdMixin, Base):
    __tablename__ = "audit_rule_jobs"
    __table_args__ = (Index("ix_audit_rule_jobs_project", "project_id", "created_at"),)
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"))
    project_id: Mapped[str] = mapped_column(ForeignKey("audit_projects.id"))
