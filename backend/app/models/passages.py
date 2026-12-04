from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, one_of, timestamp

HPI, ROS, EXAM, ASSESSMENT_PLAN, TIME = "hpi", "ros", "exam", "assessment_plan", "time"
PASSAGE_SECTIONS = (HPI, ROS, EXAM, ASSESSMENT_PLAN)
SECTIONS = (*PASSAGE_SECTIONS, TIME)
SECTION_LENGTH = 16
BAND_LOOKUP = "(ARRAY[band_0, band_1, band_2, band_3])"
CLUSTERED = text("cluster_id IS NOT NULL")
FLAGGED = text("flagged_at IS NOT NULL")


class PassageNote(Base):
    __tablename__ = "passage_notes"
    __table_args__ = (
        Index("ix_passage_notes_provider_day", "provider_id", "service_date"),
        Index("ix_passage_notes_patient", "patient_key", "service_date"),
        Index("ix_passage_notes_service_date", "service_date"),
    )
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    note_id: Mapped[str] = mapped_column(ForeignKey("notes.id"), unique=True)
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"))
    provider_id: Mapped[str] = mapped_column(ForeignKey("providers.id"))
    patient_key: Mapped[int | None] = mapped_column(BigInteger)
    service_date: Mapped[date] = mapped_column(Date)
    text_revision: Mapped[int] = mapped_column(Integer)
    indexed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.clock_timestamp())


class PassageCluster(Base):
    __tablename__ = "passage_clusters"
    __table_args__ = (
        Index("ix_passage_clusters_flagged", "practice_id", "flagged_at", postgresql_where=FLAGGED),
        CheckConstraint("(approved_by IS NULL) = (approved_at IS NULL)", name="approved_together"),
    )
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.clock_timestamp())
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"))
    first_note_id: Mapped[str] = mapped_column(ForeignKey("notes.id"))
    first_seen: Mapped[date] = mapped_column(Date)
    template: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    flagged_at: Mapped[datetime | None] = timestamp()
    approved_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = timestamp()


class Passage(Base):
    __tablename__ = "passages"
    __table_args__ = (
        one_of("section", SECTIONS),
        CheckConstraint("start_offset >= 0 AND end_offset > start_offset", name="offsets_ordered"),
        CheckConstraint("word_count >= 0", name="word_count_min"),
        Index("ix_passages_bands", text(BAND_LOOKUP), postgresql_using="gin"),
        Index("ix_passages_cluster", "cluster_id", postgresql_where=CLUSTERED),
    )
    note_ref: Mapped[int] = mapped_column(ForeignKey("passage_notes.id", ondelete="CASCADE"), primary_key=True)
    ordinal: Mapped[int] = mapped_column(Integer, primary_key=True)
    section: Mapped[str] = mapped_column(String(SECTION_LENGTH))
    start_offset: Mapped[int] = mapped_column(Integer)
    end_offset: Mapped[int] = mapped_column(Integer)
    word_count: Mapped[int] = mapped_column(Integer)
    exact_hash: Mapped[int] = mapped_column(BigInteger)
    simhash: Mapped[int] = mapped_column(BigInteger)
    band_0: Mapped[int] = mapped_column(BigInteger)
    band_1: Mapped[int] = mapped_column(BigInteger)
    band_2: Mapped[int] = mapped_column(BigInteger)
    band_3: Mapped[int] = mapped_column(BigInteger)
    cluster_id: Mapped[int | None] = mapped_column(ForeignKey("passage_clusters.id"))
