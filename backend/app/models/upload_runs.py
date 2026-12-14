from datetime import date

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, LedgerMixin, one_of

UPLOAD_CHANNEL, EMAIL_CHANNEL, FOLDER_CHANNEL, EHR_CHANNEL = "upload", "email", "folder", "ehr"
RUN_CHANNELS = (UPLOAD_CHANNEL, EMAIL_CHANNEL, FOLDER_CHANNEL, EHR_CHANNEL)
RUN_CHANNEL_LENGTH = 8
BATCH_NAME_LENGTH = 80
SYSTEM_RUN_DAY = "day IS NOT NULL"


class UploadRun(LedgerMixin, Base):
    __tablename__ = "upload_runs"
    __table_args__ = (
        one_of("channel", RUN_CHANNELS),
        CheckConstraint(f"(channel = '{UPLOAD_CHANNEL}') = (day IS NULL)", name="day_for_system_runs"),
        Index("ix_upload_runs_practice_created", "practice_id", "created_at"),
        Index(
            "uq_upload_runs_system_day",
            "practice_id",
            "channel",
            "day",
            unique=True,
            postgresql_where=text(SYSTEM_RUN_DAY),
        ),
    )
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"))
    channel: Mapped[str] = mapped_column(String(RUN_CHANNEL_LENGTH))
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    project_id: Mapped[str | None] = mapped_column(ForeignKey("audit_projects.id"))
    day: Mapped[date | None] = mapped_column(Date)
    name: Mapped[str | None] = mapped_column(String(BATCH_NAME_LENGTH))
