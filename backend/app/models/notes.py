from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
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

from app.models.accounts import PROVIDER_ROLE
from app.models.base import Base, IdMixin, LedgerMixin, one_of, timestamp, utcnow
from app.models.review_audit import OVERRIDE_NOTE_LENGTH, override_checks
from app.models.review_rounds import LEVEL_GROUPS

DECIDER_PRESENT = f"actor_id IS NOT NULL OR actor_role = '{PROVIDER_ROLE}'"
AUDITED = "audited"
NOTE_STATUSES = ("queued", "reading", "ready", "failed", "approved", "exported", "voided", AUDITED)
QUEUE_STATUSES = ("queued", "reading", "ready", "failed")
VOIDED = "voided"
SETTLED_STATUSES = ("approved", "exported")
LANES = ("approve", "coder", "provider", "compliance")
ANALYSIS_STATUSES = ("queued", "running", "succeeded", "failed", "superseded")
SUGGESTION_KINDS = (
    "em",
    "diagnosis",
    "modifier",
    "code_review",
    "cdi_gap",
    "cdi_query",
    "audit_risk",
    "audit_finding",
    "mips",
)
SUGGESTION_KIND_INCLUDED = ["code_before", "code_after", "action"]
CHOICES = ("accept", "keep", "ask", "add", "skip")
CODE_SET_KINDS = ("billed", "final")
LANE_REASONS = (
    "flagged",
    "levels_too_high",
    "audit_risk",
    "waiting_on_provider",
    "code_changes",
    "questions",
    "matches",
    "returned",
    "same_visit",
)


class Batch(LedgerMixin, Base):
    __tablename__ = "batches"
    __table_args__ = (
        one_of("source", ("upload", "intake", "fhir")),
        Index("ix_batches_practice_created", "practice_id", "created_at"),
        Index("ix_batches_upload_run", "upload_run", postgresql_where=text("upload_run IS NOT NULL")),
    )
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"))
    provider_id: Mapped[str] = mapped_column(ForeignKey("providers.id"))
    service_date: Mapped[date] = mapped_column(Date)
    place_code: Mapped[str] = mapped_column(ForeignKey("places_of_service.code"))
    visit_type: Mapped[str] = mapped_column(String(40))
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    source: Mapped[str] = mapped_column(String(12), default="upload")
    upload_run: Mapped[str | None] = mapped_column(String(36))


class Note(IdMixin, Base):
    __tablename__ = "notes"
    __table_args__ = (
        Index(
            "uq_notes_scope_file",
            "practice_id",
            "project_id",
            "file_sha256",
            unique=True,
            postgresql_nulls_not_distinct=True,
            postgresql_where=text(f"status <> '{VOIDED}'"),
        ),
        Index("ix_notes_work", "practice_id", "status", "lane", "due_at"),
        Index(
            "ix_notes_regular_work",
            "practice_id",
            "status",
            "lane",
            "due_at",
            postgresql_where=text("project_id IS NULL"),
        ),
        Index("ix_notes_visit", "practice_id", "service_date", "provider_id"),
        Index("ix_notes_project", "project_id", "service_date", postgresql_where=text("project_id IS NOT NULL")),
        one_of("status", NOTE_STATUSES),
        CheckConstraint("lane IS NULL OR lane IN ('approve', 'coder', 'provider', 'compliance')", name="lane_allowed"),
        CheckConstraint(
            "lane_reason IS NULL OR lane_reason IN (" + ", ".join(f"'{item}'" for item in LANE_REASONS) + ")",
            name="lane_reason_allowed",
        ),
        one_of("level_group", LEVEL_GROUPS),
    )
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"))
    batch_id: Mapped[str] = mapped_column(ForeignKey("batches.id"), index=True)
    provider_id: Mapped[str] = mapped_column(ForeignKey("providers.id"), index=True)
    file_key: Mapped[str] = mapped_column(String(300))
    file_name: Mapped[str] = mapped_column(String(255))
    file_sha256: Mapped[str] = mapped_column(String(64))
    file_bytes: Mapped[int] = mapped_column(Integer)
    patient_name: Mapped[str | None] = mapped_column(String(200))
    patient_age: Mapped[int | None] = mapped_column(Integer)
    patient_sex: Mapped[str | None] = mapped_column(String(16))
    patient_birth_date: Mapped[date | None] = mapped_column(Date)
    service_date: Mapped[date] = mapped_column(Date)
    visit_type: Mapped[str] = mapped_column(String(40))
    place_code: Mapped[str] = mapped_column(String(2))
    status: Mapped[str] = mapped_column(String(16), default="queued")
    lane: Mapped[str | None] = mapped_column(String(16))
    lane_reason: Mapped[str | None] = mapped_column(String(24))
    headline: Mapped[str | None] = mapped_column(String(120))
    level_group: Mapped[str | None] = mapped_column(String(16))
    sampleable: Mapped[bool] = mapped_column(Boolean, default=False)
    flag_reason: Mapped[str | None] = mapped_column(Text)
    flagged_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    compliance_cleared_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    compliance_cleared_analysis_id: Mapped[str | None] = mapped_column(String(36))
    current_analysis_id: Mapped[str | None] = mapped_column(String(36))
    approved_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = timestamp()
    exported_at: Mapped[datetime | None] = timestamp()
    due_at: Mapped[datetime] = timestamp(nullable=False)
    assigned_to: Mapped[str | None] = mapped_column(ForeignKey("users.id"), index=True)
    payer: Mapped[str | None] = mapped_column(String(64))
    voided_at: Mapped[datetime | None] = timestamp()
    voided_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    void_reason: Mapped[str | None] = mapped_column(Text)
    status_before_void: Mapped[str | None] = mapped_column(String(16))
    impact_cents: Mapped[int | None] = mapped_column(Integer)
    returned_at: Mapped[datetime | None] = timestamp()
    project_id: Mapped[str | None] = mapped_column(ForeignKey("audit_projects.id"))


class NoteText(LedgerMixin, Base):
    __tablename__ = "note_texts"
    __table_args__ = (UniqueConstraint("note_id", "revision"), one_of("source", ("document", "addendum")))
    note_id: Mapped[str] = mapped_column(ForeignKey("notes.id"))
    revision: Mapped[int] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(12))
    text: Mapped[str] = mapped_column(Text)
    addendum_request_id: Mapped[str | None] = mapped_column(ForeignKey("addendum_requests.id"))


class Analysis(LedgerMixin, Base):
    __tablename__ = "analyses"
    __table_args__ = (
        UniqueConstraint("note_id", "revision"),
        Index("ix_analyses_queue", "status", "requested_at"),
        Index("ix_analyses_finished_at", "finished_at"),
        one_of("status", ANALYSIS_STATUSES),
    )
    note_id: Mapped[str] = mapped_column(ForeignKey("notes.id"))
    revision: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(24))
    status: Mapped[str] = mapped_column(String(12), default="queued")
    text_revision: Mapped[int | None] = mapped_column(Integer)
    context: Mapped[dict[str, Any]] = mapped_column(JSONB)
    model: Mapped[str | None] = mapped_column(String(60))
    prompt_version: Mapped[str | None] = mapped_column(String(20))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    started_at: Mapped[datetime | None] = timestamp()
    finished_at: Mapped[datetime | None] = timestamp()
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    cost_microusd: Mapped[int | None] = mapped_column(BigInteger)
    price_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    response_key: Mapped[str | None] = mapped_column(String(300))
    report: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(String(300))
    prompt_key: Mapped[str | None] = mapped_column(String(300))
    prompt_sha256: Mapped[str | None] = mapped_column(String(64))
    app_version: Mapped[str | None] = mapped_column(String(64))
    generation: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    document_key: Mapped[str | None] = mapped_column(String(300))


class Suggestion(LedgerMixin, Base):
    __tablename__ = "suggestions"
    __table_args__ = (
        UniqueConstraint("analysis_id", "key"),
        one_of("kind", SUGGESTION_KINDS),
        Index("ix_suggestions_analysis_kind", "analysis_id", "kind", postgresql_include=SUGGESTION_KIND_INCLUDED),
    )
    analysis_id: Mapped[str] = mapped_column(ForeignKey("analyses.id"))
    note_id: Mapped[str] = mapped_column(ForeignKey("notes.id"), index=True)
    kind: Mapped[str] = mapped_column(String(16))
    key: Mapped[str] = mapped_column(String(80))
    code_before: Mapped[str | None] = mapped_column(String(12))
    code_after: Mapped[str | None] = mapped_column(String(12))
    action: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(300))
    reasoning: Mapped[str] = mapped_column(Text)
    evidence: Mapped[list[str]] = mapped_column(JSONB, default=list)
    severity: Mapped[str | None] = mapped_column(String(12))
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)


class Decision(LedgerMixin, Base):
    __tablename__ = "decisions"
    __table_args__ = (
        Index("ix_decisions_note_key", "note_id", "suggestion_key", "created_at"),
        one_of("choice", CHOICES),
        *override_checks(),
        CheckConstraint(DECIDER_PRESENT, name="actor_present"),
    )
    note_id: Mapped[str] = mapped_column(ForeignKey("notes.id"))
    analysis_id: Mapped[str] = mapped_column(ForeignKey("analyses.id"))
    suggestion_key: Mapped[str] = mapped_column(String(80))
    choice: Mapped[str] = mapped_column(String(8))
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    actor_role: Mapped[str | None] = mapped_column(String(16))
    override_reason: Mapped[str | None] = mapped_column(String(24))
    override_note: Mapped[str | None] = mapped_column(String(OVERRIDE_NOTE_LENGTH))


class CodeSet(LedgerMixin, Base):
    __tablename__ = "code_sets"
    __table_args__ = (
        UniqueConstraint("note_id", "kind", "revision"),
        one_of("kind", CODE_SET_KINDS),
        *override_checks(),
    )
    note_id: Mapped[str] = mapped_column(ForeignKey("notes.id"))
    kind: Mapped[str] = mapped_column(String(8))
    revision: Mapped[int] = mapped_column(Integer)
    codes: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    reason: Mapped[str] = mapped_column(String(40))
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    actor_role: Mapped[str | None] = mapped_column(String(16))
    override_reason: Mapped[str | None] = mapped_column(String(24))
    override_note: Mapped[str | None] = mapped_column(String(OVERRIDE_NOTE_LENGTH))
