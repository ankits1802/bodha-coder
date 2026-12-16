from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, LedgerMixin, timestamp

DRIVE_SCOPE_LENGTH = 300
DRIVE_EMAIL_LENGTH = 320
DRIVE_SUBJECT_LENGTH = 128
DRIVE_REASON_LENGTH = 16
DISCONNECTED, REPLACED, REFUSED = "disconnected", "replaced", "refused"
DRIVE_REVOKE_REASONS = (DISCONNECTED, REPLACED, REFUSED)
LIVE_DRIVE_CONNECTION = "revoked_at IS NULL"


def _reasons() -> str:
    allowed = ", ".join(f"'{reason}'" for reason in DRIVE_REVOKE_REASONS)
    return f"revoked_reason IS NULL OR revoked_reason IN ({allowed})"


class DriveConnection(LedgerMixin, Base):
    __tablename__ = "drive_connections"
    __table_args__ = (
        Index(
            "uq_drive_connections_live",
            "practice_id",
            "user_id",
            unique=True,
            postgresql_where=text(LIVE_DRIVE_CONNECTION),
        ),
        Index("ix_drive_connections_subject", "google_subject"),
        CheckConstraint("(revoked_at IS NULL) = (sealed_refresh_token IS NOT NULL)", name="token_while_live"),
        CheckConstraint("(revoked_at IS NULL) = (revoked_reason IS NULL)", name="revoked_with_reason"),
        CheckConstraint(_reasons(), name="revoked_reason_allowed"),
    )
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    sealed_refresh_token: Mapped[str | None] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(String(DRIVE_SCOPE_LENGTH))
    google_email: Mapped[str] = mapped_column(String(DRIVE_EMAIL_LENGTH))
    google_subject: Mapped[str] = mapped_column(String(DRIVE_SUBJECT_LENGTH))
    last_used_at: Mapped[datetime | None] = timestamp()
    revoked_at: Mapped[datetime | None] = timestamp()
    revoked_reason: Mapped[str | None] = mapped_column(String(DRIVE_REASON_LENGTH))
