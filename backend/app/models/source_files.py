from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy import text as sql_text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, LedgerMixin, one_of, timestamp, utcnow
from app.models.upload_runs import RUN_CHANNEL_LENGTH, RUN_CHANNELS

__all__ = [
    "PART_KINDS",
    "PART_OUTCOMES",
    "READ_STATUSES",
    "SOURCE_KINDS",
    "SOURCE_STATES",
    "SPLIT_REASONS",
    "SourceFile",
    "SourceNote",
    "SourcePart",
    "SourceRead",
    "SourceSplit",
]

SOURCE_KINDS = ("pdf", "word")
SOURCE_STATES = ("reading", "waiting", "splitting", "placing", "split", "whole", "removed", "failed")
READ_STATUSES = ("queued", "running", "answered", "failed")
SPLIT_REASONS = ("bodha", "person", "changed", "undone", "whole")
PART_KINDS = ("note", "left_out")
PART_OUTCOMES = ("note", "already_uploaded", "same_visit", "not_this_provider", "outside_codes", "removed")
KIND_LENGTH, STATE_LENGTH, OUTCOME_LENGTH = 8, 10, 20
FILE_NAME_LENGTH, FILE_KEY_LENGTH, ERROR_LENGTH = 300, 300, 300
MODEL_LENGTH, VERSION_LENGTH, DIGEST_LENGTH = 60, 20, 64


class SourceFile(IdMixin, Base):
    __tablename__ = "source_files"
    __table_args__ = (
        one_of("channel", RUN_CHANNELS),
        one_of("kind", SOURCE_KINDS),
        one_of("state", SOURCE_STATES),
        CheckConstraint("pages > 0", name="has_pages"),
        Index(
            "uq_source_files_practice_project_sha256",
            "practice_id",
            "project_id",
            "sha256",
            unique=True,
            postgresql_where=sql_text("state <> 'removed'"),
            postgresql_nulls_not_distinct=True,
        ),
        Index("ix_source_files_practice_state", "practice_id", "state", "created_at"),
        Index("ix_source_files_project_id", "project_id"),
        Index("ix_source_files_upload_run_id", "upload_run_id"),
        Index("ix_source_files_uploaded_by", "uploaded_by"),
    )
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"))
    project_id: Mapped[str | None] = mapped_column(ForeignKey("audit_projects.id"))
    upload_run_id: Mapped[str | None] = mapped_column(ForeignKey("upload_runs.id"))
    uploaded_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    channel: Mapped[str] = mapped_column(String(RUN_CHANNEL_LENGTH))
    file_name: Mapped[str] = mapped_column(String(FILE_NAME_LENGTH))
    kind: Mapped[str] = mapped_column(String(KIND_LENGTH))
    sha256: Mapped[str] = mapped_column(String(DIGEST_LENGTH))
    size_bytes: Mapped[int] = mapped_column(Integer)
    pages: Mapped[int] = mapped_column(Integer)
    state: Mapped[str] = mapped_column(String(STATE_LENGTH), default="reading")
    error: Mapped[str | None] = mapped_column(String(ERROR_LENGTH))


class SourceRead(IdMixin, Base):
    __tablename__ = "source_reads"
    __table_args__ = (
        one_of("status", READ_STATUSES),
        Index("ix_source_reads_queue", "status", "requested_at"),
        Index("ix_source_reads_source", "source_id", "created_at"),
        Index("ix_source_reads_practice_id", "practice_id"),
    )
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"))
    source_id: Mapped[str] = mapped_column(ForeignKey("source_files.id"))
    status: Mapped[str] = mapped_column(String(STATE_LENGTH), default="queued")
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    refusals: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime | None] = timestamp()
    finished_at: Mapped[datetime | None] = timestamp()
    error: Mapped[str | None] = mapped_column(String(ERROR_LENGTH))
    model: Mapped[str | None] = mapped_column(String(MODEL_LENGTH))
    prompt_version: Mapped[str | None] = mapped_column(String(VERSION_LENGTH))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    cost_microusd: Mapped[int | None] = mapped_column(BigInteger)
    price_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    answer: Mapped[dict[str, Any] | None] = mapped_column(JSONB)


class SourceSplit(LedgerMixin, Base):
    __tablename__ = "source_splits"
    __table_args__ = (
        UniqueConstraint("source_id", "revision", name="uq_source_splits_source_revision"),
        one_of("reason", SPLIT_REASONS),
        Index("ix_source_splits_practice_id", "practice_id"),
        Index("ix_source_splits_actor_id", "actor_id"),
    )
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"))
    source_id: Mapped[str] = mapped_column(ForeignKey("source_files.id"))
    revision: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(KIND_LENGTH))
    notes: Mapped[list[list[int]]] = mapped_column(JSONB)
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))


class SourcePart(LedgerMixin, Base):
    __tablename__ = "source_parts"
    __table_args__ = (
        UniqueConstraint("split_id", "position", name="uq_source_parts_split_position"),
        one_of("kind", PART_KINDS),
        CheckConstraint("(kind = 'note') = (file_key IS NOT NULL AND sha256 IS NOT NULL)", name="file_for_notes"),
        Index("ix_source_parts_practice_id", "practice_id"),
    )
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"))
    split_id: Mapped[str] = mapped_column(ForeignKey("source_splits.id"))
    position: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(KIND_LENGTH))
    pages: Mapped[list[int]] = mapped_column(JSONB)
    file_key: Mapped[str | None] = mapped_column(String(FILE_KEY_LENGTH))
    sha256: Mapped[str | None] = mapped_column(String(DIGEST_LENGTH))


class SourceNote(LedgerMixin, Base):
    __tablename__ = "source_notes"
    __table_args__ = (
        UniqueConstraint("part_id", name="uq_source_notes_part"),
        one_of("outcome", PART_OUTCOMES),
        CheckConstraint("outcome <> 'note' OR note_id IS NOT NULL", name="note_when_made"),
        Index("ix_source_notes_note_id", "note_id"),
        Index("ix_source_notes_practice_id", "practice_id"),
    )
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"))
    part_id: Mapped[str] = mapped_column(ForeignKey("source_parts.id"))
    outcome: Mapped[str] = mapped_column(String(OUTCOME_LENGTH))
    note_id: Mapped[str | None] = mapped_column(ForeignKey("notes.id"))
