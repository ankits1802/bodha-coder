from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, ForeignKey, Index, SmallInteger, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, one_of, timestamp

LEVEL_CORRECT, BILLED_LOWER, BILLED_HIGHER = "level_correct", "billed_lower", "billed_higher"
LEVEL_GROUPS = (LEVEL_CORRECT, BILLED_LOWER, BILLED_HIGHER)
SAMPLED_GROUPS = (LEVEL_CORRECT, BILLED_LOWER)
CHECKING, APPROVABLE, APPROVED, ENDED = "checking", "approvable", "approved", "ended"
ROUND_STATUSES = (CHECKING, APPROVABLE, APPROVED, ENDED)
OPEN_ROUND_STATUSES = (CHECKING, APPROVABLE)
AGREED, CHANGED = "agreed", "changed"
SAMPLE_RESULTS = (AGREED, CHANGED)


class ReviewRound(IdMixin, Base):
    __tablename__ = "review_rounds"
    __table_args__ = (
        one_of("level_group", SAMPLED_GROUPS),
        one_of("status", ROUND_STATUSES),
        Index(
            "uq_review_rounds_open_scope",
            "practice_id",
            "project_id",
            "level_group",
            unique=True,
            postgresql_nulls_not_distinct=True,
            postgresql_where=text("status IN ('checking', 'approvable')"),
        ),
    )
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"), index=True)
    project_id: Mapped[str | None] = mapped_column(ForeignKey("audit_projects.id"))
    level_group: Mapped[str] = mapped_column(String(16))
    percent: Mapped[int] = mapped_column(SmallInteger)
    pass_percent: Mapped[int] = mapped_column(SmallInteger)
    seed: Mapped[int] = mapped_column(BigInteger)
    drawn_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(12), default=CHECKING)
    widened: Mapped[bool] = mapped_column(Boolean, default=False)
    approved_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = timestamp()


class RoundNote(IdMixin, Base):
    __tablename__ = "review_round_notes"
    __table_args__ = (
        one_of("result", SAMPLE_RESULTS),
        Index("uq_review_round_notes_live_note", "note_id", unique=True, postgresql_where=text("released_at IS NULL")),
        Index("uq_review_round_notes_round_note", "round_id", "note_id", unique=True),
    )
    round_id: Mapped[str] = mapped_column(ForeignKey("review_rounds.id"), index=True)
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"))
    note_id: Mapped[str] = mapped_column(ForeignKey("notes.id"))
    analysis_id: Mapped[str | None] = mapped_column(String(36))
    sampled: Mapped[bool] = mapped_column(Boolean, default=False)
    result: Mapped[str | None] = mapped_column(String(8))
    checked_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    checked_at: Mapped[datetime | None] = timestamp()
    released_at: Mapped[datetime | None] = timestamp()
    skipped: Mapped[bool] = mapped_column(Boolean, default=False)
